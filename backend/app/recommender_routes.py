from collections import Counter, defaultdict
from datetime import timedelta
import math

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from .db import Event, Feedback, LearningSession, Resource, now
from .recommenders.base import ModelUnavailable
from .recommenders.registry import FAMILIES, REGISTRY, describe
from .recommenders.semantic import encoder
from .recommenders.service import recommend


class Preview(BaseModel):
    interests: list[str] = Field(default_factory=list, max_length=12)
    limit: int = Field(default=6, ge=1, le=20)
    parameters: dict = Field(default_factory=dict)

    @field_validator('interests')
    @classmethod
    def valid_interests(cls, values):
        if any(len(v) > 80 or not v.strip() for v in values):
            raise ValueError('Centres d’intérêt invalides')
        return values


def install_recommenders(app, db_session, current_user, visible, public_resource):
    def admin(user=Depends(current_user)):
        if user.role != 'admin':
            raise HTTPException(403, 'Accès administrateur requis')
        return user

    def run(id_, interests, limit, parameters, db):
        if id_ not in REGISTRY:
            raise HTTPException(404, 'Algorithme inconnu')
        resources = list(db.scalars(select(Resource).where(*visible()).limit(5001)))
        counts = dict(db.execute(select(Event.resource_id, func.count(func.distinct(Event.user_id))).group_by(Event.resource_id)).all())
        try:
            result = recommend(id_, resources, interests, counts, limit, parameters)
        except ModelUnavailable as error:
            raise HTTPException(503, str(error))
        except ValueError as error:
            raise HTTPException(422, str(error))
        ranked = result.pop('ranked')
        result['items'] = [{**public_resource(r), 'score': score, 'reason': result['reason']} for r, score in ranked]
        return result

    @app.get('/algorithms')
    def available(user=Depends(current_user)):
        return {'families': FAMILIES, 'algorithms': [describe(row) for row in REGISTRY.values()]}

    @app.get('/recommendations')
    def recommendations(algorithm: str = 'tfidf', limit: int = Query(6, ge=1, le=20), user=Depends(current_user), db=Depends(db_session)):
        if algorithm not in REGISTRY:
            raise HTTPException(404, 'Algorithme inconnu')
        resources = list(db.scalars(select(Resource).where(*visible()).limit(5001)))
        if len(resources) > 5000:
            raise HTTPException(422, 'Le pilote est limité à 5000 ressources actives')

        cutoff = now() - timedelta(days=90)
        events = list(db.scalars(select(Event).where(Event.received_at >= cutoff).order_by(Event.received_at.desc()).limit(100001)))
        if len(events) > 100000:
            events = events[:100000]
        own_events = [event for event in events if event.user_id == user.id]
        sessions = list(db.scalars(select(LearningSession).where(LearningSession.user_id == user.id, LearningSession.created_at >= cutoff)))
        feedback_rows = list(db.scalars(select(Feedback).where(Feedback.user_id == user.id)))
        feedback_by_resource = {row.resource_id: row for row in feedback_rows}

        # Turn clicks, watch time, completion, replay, and explicit feedback into
        # decayed item signals, then propagate positive signals to topic/tag affinities.
        signals = defaultdict(float)
        watched = defaultdict(float)
        last_touch = {}
        distinct_users = defaultdict(set)
        current_time = now()
        for event in events:
            received_at = event.received_at.replace(tzinfo=current_time.tzinfo) if event.received_at.tzinfo is None else event.received_at
            age_days = max(0, (current_time - received_at).total_seconds() / 86400)
            decay = math.exp(-age_days / 30)
            distinct_users[event.resource_id].add(event.user_id)
            if event.event_type == 'heartbeat':
                start, end = event.payload.get('from_seconds'), event.payload.get('to_seconds')
                if type(start) in (int, float) and type(end) in (int, float):
                    seconds = max(0, min(60, end - start))
                    watched[event.resource_id] += seconds
                    signals[event.resource_id] += min(3.0, seconds / 30) * decay
            elif event.event_type in ('play', 'playing'):
                signals[event.resource_id] += .35 * decay
            elif event.event_type == 'ended':
                signals[event.resource_id] += 1.25 * decay
            elif event.event_type == 'seek' and event.payload.get('reason') != 'resume':
                start, end = event.payload.get('from_seconds'), event.payload.get('to_seconds')
                if type(start) in (int, float) and type(end) in (int, float):
                    signals[event.resource_id] += (.2 if end < start else -.12) * decay
            last_touch[(event.user_id, event.resource_id)] = max(last_touch.get((event.user_id, event.resource_id), 0), event.received_at.timestamp())
        clicks = Counter(session.resource_id for session in sessions)
        for session in sessions:
            created_at = session.created_at.replace(tzinfo=current_time.tzinfo) if session.created_at.tzinfo is None else session.created_at
            signals[session.resource_id] += .7 * math.exp(-max(0, (current_time - created_at).total_seconds() / 86400) / 30)
        for row in feedback_rows:
            signals[row.resource_id] += (4.0 if row.favorite else 0) + (3.0 if row.useful is True else -4.0 if row.useful is False else 0)

        resource_by_id = {resource.id: resource for resource in resources}
        affinities = defaultdict(float)
        seen = set()
        for resource_id, value in signals.items():
            resource = resource_by_id.get(resource_id)
            if not resource:
                continue
            seen.add(resource_id)
            for feature in [resource.topic, *resource.tags, resource.course_id or '']:
                feature = feature.strip().lower()
                if feature:
                    affinities[feature] += value
        positive_total = sum(max(0, value) for value in affinities.values())
        explicit_text = ' '.join(user.interests or [])
        implicit_terms = [key for key, value in affinities.items() if value > 0]
        profile_text = ' '.join([explicit_text, *implicit_terms]).strip()
        try:
            base_limit = min(len(resources), max(limit, 50))
            result = recommend(algorithm, resources, [profile_text] if profile_text else [], {r.id: len(distinct_users[r.id]) for r in resources}, base_limit)
        except ModelUnavailable as error:
            raise HTTPException(503, str(error))
        except ValueError as error:
            raise HTTPException(422, str(error))

        ranked = result.pop('ranked')
        content_scores = {resource.id: score for resource, score in ranked}
        max_content = max(content_scores.values(), default=0)
        max_popularity = max((math.log1p(len(distinct_users[r.id])) for r in resources), default=0)
        scored = []
        for resource in resources:
            content = content_scores.get(resource.id, 0) / max_content if max_content > 0 else 0
            features = [resource.topic, *resource.tags, resource.course_id or '']
            personal = sum(max(0, affinities.get(feature.strip().lower(), 0)) for feature in features if feature.strip())
            personal = min(1.0, personal / positive_total * 4) if positive_total else 0
            popularity = math.log1p(len(distinct_users[resource.id])) / max_popularity if max_popularity else 0
            feedback_row = feedback_by_resource.get(resource.id)
            negative = feedback_row is not None and feedback_row.useful is False
            score = .48 * content + .37 * personal + .15 * popularity
            if negative:
                score *= .2
            elif resource.id in seen and not (feedback_row and feedback_row.favorite):
                score *= .62
            if not profile_text and not positive_total:
                score = .8 * popularity + .2 * content
            if feedback_row and feedback_row.favorite:
                score += .12
            reason = ('Because you liked similar topics' if personal >= .2 else 'Popular with learners' if popularity >= .5 else 'A fresh pick for your learning path')
            if resource.id in seen:
                reason = 'Continue exploring this topic'
            scored.append((resource, score, reason))
        scored.sort(key=lambda row: (-row[1], row[0].id))
        chosen = []
        while scored and len(chosen) < limit:
            best_index, best_value = 0, float('-inf')
            for index, (candidate, base_score, _) in enumerate(scored):
                redundancy = 0.0
                if chosen:
                    candidate_features = {str(v).strip().lower() for v in [candidate.topic, *candidate.tags] if v}
                    similarities = []
                    for selected, _, _ in chosen:
                        selected_features = {str(v).strip().lower() for v in [selected.topic, *selected.tags] if v}
                        union = candidate_features | selected_features
                        similarities.append(len(candidate_features & selected_features) / len(union) if union else 0)
                    redundancy = max(similarities, default=0)
                mmr_score = .82 * base_score - .18 * redundancy
                if mmr_score > best_value:
                    best_index, best_value = index, mmr_score
            chosen.append(scored.pop(best_index))
        result.update({
            'profile_source': 'interests_and_interactions' if own_events or feedback_rows else 'declared_interests_or_popularity',
            'signals_used': {'clicks': sum(clicks.values()), 'watch_seconds': round(sum(watched.values())), 'likes': sum(row.favorite for row in feedback_rows), 'helpful_votes': sum(row.useful is not None for row in feedback_rows), 'interacted_resources': len(seen)},
            'reason': 'Ranked with declared interests, clicks, watch time, completion, likes, usefulness feedback, recency, and learner popularity.',
            'items': [{**public_resource(resource), 'score': round(score, 4), 'reason': reason} for resource, score, reason in chosen],
        })
        return result

    @app.get('/admin/algorithms')
    def catalogue(user=Depends(admin)):
        return {'families': FAMILIES, 'algorithms': [describe(row) for row in REGISTRY.values()]}

    @app.get('/admin/algorithms/{id_}')
    def detail(id_: str, user=Depends(admin)):
        if id_ not in REGISTRY:
            raise HTTPException(404, 'Algorithme inconnu')
        return describe(REGISTRY[id_], include_source=True)

    @app.post('/admin/algorithms/{id_}/preview')
    def preview(id_: str, data: Preview, user=Depends(admin), db=Depends(db_session)):
        return run(id_, data.interests, data.limit, data.parameters, db)

    @app.post('/admin/semantic-model/prepare')
    def prepare(user=Depends(admin)):
        try:
            return encoder.prepare()
        except ModelUnavailable as error:
            raise HTTPException(503, str(error))

    @app.get('/admin/semantic-model')
    def model_status(user=Depends(admin)):
        return encoder.status()
