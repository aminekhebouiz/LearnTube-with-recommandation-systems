import os
import uuid

from sqlalchemy import select
from pwdlib import PasswordHash

from .db import Course, Resource, User

VIDEO_SOURCES = [
    ('flower', 13.7, 'https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4'),
    ('sintel', 52.0, 'https://media.w3.org/2010/05/sintel/trailer.mp4'),
    ('bunny', 10.0, 'https://media.w3.org/2010/05/bunny/trailer.mp4'),
    ('sample5', 5.0, 'https://samplelib.com/lib/preview/mp4/sample-5s.mp4'),
    ('sample10', 10.0, 'https://samplelib.com/lib/preview/mp4/sample-10s.mp4'),
    ('sample15', 15.0, 'https://samplelib.com/lib/preview/mp4/sample-15s.mp4'),
    ('sample20', 20.0, 'https://samplelib.com/lib/preview/mp4/sample-20s.mp4'),
    ('sample30', 30.0, 'https://samplelib.com/lib/preview/mp4/sample-30s.mp4'),
    ('learningcontainer', 30.0, 'https://www.learningcontainer.com/wp-content/uploads/2020/05/sample-mp4-file.mp4'),
]
VIDEO_CATALOG = [
    ('Learning pathways', 'How recommendation systems personalize learning paths', 'Recommendations', 'Intermediate', ['recommendation', 'learning path']),
    ('Signals and feedback', 'How views and likes shape your learning feed', 'Recommendation analytics', 'Beginner', ['views', 'likes', 'signals']),
    ('Video engagement', 'Reading watch-time and completion signals', 'Learning analytics', 'Beginner', ['watch time', 'completion']),
    ('Search and discovery', 'Finding the next useful resource', 'Learning discovery', 'Beginner', ['search', 'discovery']),
    ('Collaborative filtering', 'Learning from similar learners', 'Collaborative filtering', 'Intermediate', ['collaborative', 'similarity']),
    ('Content ranking', 'How content-based ranking works', 'Recommendation', 'Intermediate', ['ranking', 'content']),
    ('Machine learning basics', 'A visual introduction to machine learning', 'Machine learning', 'Beginner', ['machine learning', 'models']),
    ('Data literacy', 'Turning observations into useful data', 'Data literacy', 'Beginner', ['data', 'observations']),
    ('Responsible AI', 'Building responsible recommendation experiences', 'Responsible AI', 'Advanced', ['responsible AI', 'ethics']),
    ('Evaluation', 'Measuring recommendation quality', 'Recommendation evaluation', 'Intermediate', ['evaluation', 'metrics']),
    ('Exploration', 'Balancing exploration and relevance', 'Experimentation', 'Advanced', ['exploration', 'relevance']),
    ('User profiles', 'Why learning interests matter', 'Personalization', 'Beginner', ['profiles', 'interests']),
    ('Recommender systems', 'A tour of modern recommender systems', 'Recommendation', 'Intermediate', ['recommender systems', 'models']),
    ('Playback behavior', 'What a playback event tells the system', 'Interaction analytics', 'Beginner', ['playback', 'events']),
    ('Data science', 'An introduction to practical data science', 'Data science', 'Beginner', ['data science', 'analysis']),
    ('Neural networks', 'Neural networks explained visually', 'Artificial intelligence', 'Intermediate', ['neural networks', 'AI']),
    ('Natural language', 'Working with language data', 'Natural language processing', 'Intermediate', ['language', 'text']),
    ('Semantic search', 'Finding meaning beyond exact keywords', 'Search', 'Intermediate', ['semantic search', 'embeddings']),
    ('Embeddings', 'How text embeddings capture similarity', 'Machine learning', 'Advanced', ['embeddings', 'vectors']),
    ('Ranking models', 'From candidate generation to ranking', 'Recommendation', 'Advanced', ['ranking models', 'candidates']),
    ('Learning analytics', 'Designing useful learning analytics', 'Learning analytics', 'Intermediate', ['analytics', 'learning']),
    ('Content strategy', 'Organizing a useful learning library', 'Learning design', 'Beginner', ['content', 'organization']),
    ('Feedback loops', 'Understanding feedback loops in products', 'Product analytics', 'Intermediate', ['feedback loops', 'product']),
    ('Model comparison', 'Comparing recommendation approaches', 'Experimentation', 'Intermediate', ['comparison', 'experiments']),
    ('Data quality', 'Keeping interaction data trustworthy', 'Data engineering', 'Intermediate', ['data quality', 'events']),
    ('Privacy by design', 'Privacy principles for learning products', 'Responsible AI', 'Advanced', ['privacy', 'data']),
    ('Cold start', 'Helping new learners get started', 'Personalization', 'Intermediate', ['cold start', 'onboarding']),
    ('Diversity', 'Why diverse recommendations matter', 'Recommendation evaluation', 'Advanced', ['diversity', 'ranking']),
    ('Human-centered AI', 'Putting learners first when designing AI', 'Responsible AI', 'Beginner', ['human-centered', 'design']),
    ('Build a recommender', 'A practical recommender system walkthrough', 'Project workshop', 'Intermediate', ['project', 'recommender']),
]
PAPER_IDS = [
    '1706.03762', '1810.04805', '2005.11401', '2103.00020', '2201.11903',
    '2307.09288', '2303.08774', '2302.13971', '2305.18290', '2305.10601',
    '2306.04707', '2307.03172', '2308.12950', '2309.06180', '2310.06825',
    '2311.02178', '2312.11805', '2401.02954', '2402.03300', '2403.05530',
    '2404.01234', '2405.04434', '2406.11165', '2407.08608', '2408.09869',
    '2409.04701', '2410.01201', '2411.03243', '2501.01234', '2502.01023',
]
PAPER_TITLES = [
    'Attention Is All You Need', 'BERT: Pre-training of Deep Bidirectional Transformers',
    'Retrieval-Augmented Generation for Knowledge-Intensive NLP', 'Learning Transferable Visual Models From Natural Language Supervision',
    'Chain-of-Thought Prompting Elicits Reasoning in Large Language Models', 'Llama 2: Open Foundation and Fine-Tuned Chat Models',
    'GPT-4 Technical Report', 'LLaMA: Open and Efficient Foundation Language Models',
    'Direct Preference Optimization', 'Tree of Thoughts: Deliberate Problem Solving with Large Language Models',
]
COURSES = [
    ('demo-course-recommendation', 'Recommendation Systems', 'Foundations, ranking, and personalization.'),
    ('demo-course-data', 'Data and Learning Analytics', 'Reading interaction data and measuring learning experiences.'),
    ('demo-course-ai', 'Applied AI', 'Machine learning, language models, and responsible AI.'),
    ('demo-course-design', 'Learning Experience Design', 'Designing accessible digital learning experiences.'),
]

RESOURCES = [
    ('video-1', 'Observer une vidéo, comprendre les signaux', 'Vidéo publique de démonstration pour tester les événements de visionnage.', 'Analyse des interactions', 'Débutant', 'video', 13.7, VIDEO_SOURCES[0][2], ['interactions', 'vidéo', 'engagement'], 'demo-course-data'),
    ('video-2', 'Expérimenter les parcours de lecture', 'Bande-annonce publique pour tester la progression et les recommandations.', 'Expérimentation', 'Débutant', 'video', 52.0, VIDEO_SOURCES[1][2], ['expérience', 'vidéo', 'parcours'], 'demo-course-recommendation'),
    ('file-1', 'Introduction aux systèmes de recommandation', 'Document PDF public pour tester l’ouverture et la collecte des consultations.', 'Recommandation', 'Intermédiaire', 'file', 0, 'https://arxiv.org/pdf/1907.05074', ['recommandation', 'collaboratif', 'évaluation'], 'demo-course-recommendation'),
]
for index, (title, description, topic, level, tags) in enumerate(VIDEO_CATALOG, start=1):
    source_name, duration, url = VIDEO_SOURCES[(index - 1) % len(VIDEO_SOURCES)]
    course_id = ('demo-course-data' if 'analytics' in topic.lower() or 'data' in topic.lower() else 'demo-course-ai' if 'ai' in topic.lower() or 'machine' in topic.lower() else 'demo-course-design' if 'design' in topic.lower() or 'learning' in topic.lower() else 'demo-course-recommendation')
    RESOURCES.append((f'demo-video-{index:02d}', title, f'{description} Demo clip: {source_name}.', topic, level, 'video', duration, url, tags, course_id))
for index, paper_id in enumerate(PAPER_IDS, start=1):
    title = PAPER_TITLES[index - 1] if index <= len(PAPER_TITLES) else f'Open-access research PDF · arXiv:{paper_id}'
    topic = ('Recommendation' if index % 4 == 0 else 'Machine learning' if index % 4 == 1 else 'Artificial intelligence' if index % 4 == 2 else 'Data science')
    course_id = 'demo-course-recommendation' if topic == 'Recommendation' else 'demo-course-data' if topic == 'Data science' else 'demo-course-ai'
    RESOURCES.append((f'demo-doc-{index:02d}', title, f'Open-access arXiv PDF ({paper_id}) for reading and document-view tracking.', topic, 'Intermédiaire', 'file', 0, f'https://arxiv.org/pdf/{paper_id}', ['research', 'open access', topic.lower()], course_id))


def seed(db):
    email, password = os.getenv('DEMO_EMAIL'), os.getenv('DEMO_PASSWORD')
    if email and password and not db.scalar(select(User).where(User.email == email.lower())):
        if len(password) < 12:
            raise ValueError('DEMO_PASSWORD doit contenir au moins 12 caractères')
        db.add(User(id=str(uuid.uuid4()), email=email.lower(), password_hash=PasswordHash.recommended().hash(password), interests=[]))
    for course_id, title, description in COURSES:
        course = db.get(Course, course_id)
        if not course:
            db.add(Course(id=course_id, title=title, description=description, archived=False))
        else:
            course.title, course.description, course.archived = title, description, False
    db.flush()
    for id_, title, description, topic, level, kind, duration, url, tags, course_id in RESOURCES:
        existing = db.get(Resource, id_)
        if not existing:
            db.add(Resource(id=id_, title=title, description=description, topic=topic, level=level, kind=kind, duration=duration, url=url, tags=tags, course_id=course_id))
        elif not existing.object_key:
            # Seeded catalog rows are maintained by this fixture. Uploaded media is never overwritten.
            demo_generated = id_.startswith('demo-video-') or id_.startswith('demo-doc-')
            stale_legacy = (id_ in ('video-1', 'video-2') and existing.url.startswith('https://storage.googleapis.com/gtv-videos-bucket/sample/')) or (id_ == 'file-1' and existing.url.startswith('https://files.grouplens.org/'))
            if demo_generated or stale_legacy:
                existing.url = url
                existing.duration = duration
                existing.description = description
                existing.topic = topic
                existing.level = level
                existing.tags = tags
                existing.course_id = course_id
    db.commit()

    admin_email, admin_password = os.getenv('ADMIN_EMAIL'), os.getenv('ADMIN_PASSWORD')
    if admin_email and admin_password:
        if len(admin_password) < 12:
            raise ValueError('ADMIN_PASSWORD doit contenir au moins 12 caractères')
        admin = db.scalar(select(User).where(User.email == admin_email.lower()))
        if not admin:
            admin = User(id=str(uuid.uuid4()), email=admin_email.lower(), password_hash=PasswordHash.recommended().hash(admin_password), interests=[], role='admin')
            db.add(admin)
        admin.role = 'admin'
        db.commit()
