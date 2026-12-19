import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, setToken, type Progress, type Resource } from './api'
import { VideoPlayer } from './VideoPlayer'
import { Admin } from './Admin'
import './tube.css'

type User = { email: string; interests: string[]; role: string }
type Feedback = { favorite: boolean; useful: boolean | null }
type Recommendation = Resource & { score?: number; reason?: string }
type Selection = { resource: Resource; sessionId: string; progress: Progress; feedback: Feedback }
type Algorithm = { id: string; name: string; available: boolean }
type Signals = { clicks: number; watch_seconds: number; likes: number; helpful_votes: number; interacted_resources: number }
const topics = ['Tout', 'Recommandé', 'Vidéos', 'Documents', 'Analyse des interactions', 'Expérimentation', 'Recommandation']
const coverImages = [
  'https://images.unsplash.com/photo-1516321318423-f06f85e504b3?auto=format&fit=crop&w=900&q=80',
  'https://images.unsplash.com/photo-1516321497487-e288fb19713f?auto=format&fit=crop&w=900&q=80',
  'https://images.unsplash.com/photo-1498050108023-c5249f4df085?auto=format&fit=crop&w=900&q=80',
  'https://images.unsplash.com/photo-1519389950473-47ba0277781c?auto=format&fit=crop&w=900&q=80',
  'https://images.unsplash.com/photo-1516321318423-f06f85e504b3?auto=format&fit=crop&w=900&q=80',
]
const coverFor = (r: Resource) => coverImages[Math.abs([...r.topic].reduce((n, c) => n + c.charCodeAt(0), 0)) % coverImages.length]

export function TubeApp() {
  const [user, setUser] = useState<User | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [adminView, setAdminView] = useState(false)
  const [section, setSection] = useState('Home')
  const [topic, setTopic] = useState('Tout')
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState('')
  const [items, setItems] = useState<Resource[]>([])
  const [recommendations, setRecommendations] = useState<Recommendation[]>([])
  const [algorithms, setAlgorithms] = useState<Algorithm[]>([])
  const [algorithm, setAlgorithm] = useState('tfidf')
  const [signals, setSignals] = useState<Signals | null>(null)
  const [recommendationInfo, setRecommendationInfo] = useState('')
  const [selection, setSelection] = useState<Selection | null>(null)
  const [saved, setSaved] = useState<string[]>([])
  const [visited, setVisited] = useState<string[]>(() => { try { return JSON.parse(localStorage.getItem('learntube-history') || '[]') } catch { return [] } })
  const [filterTopic, setFilterTopic] = useState('')
  const [sortOrder, setSortOrder] = useState('title')
  const [interests, setInterests] = useState('')
  const [notice, setNotice] = useState('')
  const [revision, setRevision] = useState(0)

  const loadHome = useCallback(async () => {
    if (!user) return
    setError('')
    try {
      const pageKind = section === 'Videos' ? 'video' : section === 'Documents' ? 'file' : kind
      const includeRecommendation = section === 'Home' || section === 'Recommended' || section === 'Watch'
      const requests: [Promise<Resource[]>, Promise<{ algorithms: Algorithm[] }>, Promise<any>] = [
        api<Resource[]>(`/resources?q=${encodeURIComponent(query)}&kind=${pageKind}&topic=${encodeURIComponent(filterTopic)}&limit=100`),
        api<{ algorithms: Algorithm[] }>('/algorithms'),
        includeRecommendation ? api('/recommendations?algorithm=' + algorithm) : Promise.resolve({ items: [], reason: '', signals_used: null }),
      ]
      const [catalogue, methodList, reco] = await Promise.all(requests)
      const favoriteRows = await Promise.all(catalogue.map(async resource => ({ id: resource.id, data: await api<Feedback>(`/resources/${resource.id}/feedback`) })))
      setSaved(favoriteRows.filter(row => row.data.favorite).map(row => row.id))
      setItems(catalogue)
      setAlgorithms(methodList.algorithms)
      if (includeRecommendation) {
        setRecommendations(reco.items)
        setSignals(reco.signals_used)
        setRecommendationInfo(reco.reason)
      }
    } catch (e) { setError((e as Error).message) }
  }, [user, query, kind, algorithm, filterTopic, section])

  useEffect(() => { void loadHome() }, [loadHome, revision])

  useEffect(() => {
    if (!user || section !== 'Saved') return
    let active = true
    api<Resource[]>('/resources?limit=100').then(async resources => {
      const checks = await Promise.all(resources.map(async resource => ({ id: resource.id, feedback: await api<Feedback>(`/resources/${resource.id}/feedback`) })))
      if (active) setSaved(checks.filter(row => row.feedback.favorite).map(row => row.id))
    }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [user, section, revision])

  const visibleItems = useMemo(() => {
    if (section === 'Saved') return items.filter(r => saved.includes(r.id))
    if (section === 'History') return items.filter(r => visited.includes(r.id))
    if (section === 'Videos') return items.filter(r => r.kind === 'video')
    if (section === 'Documents') return items.filter(r => r.kind === 'file')
    return items
  }, [items, section, saved, visited])
  const topicChoices = useMemo(() => [...new Set(items.filter(r => r.kind === (section === 'Videos' ? 'video' : 'file')).map(r => r.topic))].sort(), [items, section])
  const sortedVisibleItems = useMemo(() => [...visibleItems].sort((a, b) => sortOrder === 'newest' ? b.id.localeCompare(a.id) : a.title.localeCompare(b.title)), [visibleItems, sortOrder])
  const pageCounts = useMemo(() => ({ videos: items.filter(r => r.kind === 'video').length, documents: items.filter(r => r.kind === 'file').length }), [items])

  async function login(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    const form = new FormData(event.currentTarget)
    try {
      const auth = await api('/auth/login', { method: 'POST', body: JSON.stringify(Object.fromEntries(form)) })
      setToken(auth.access_token)
      const profile = await api<User>('/me')
      setUser(profile); setInterests(profile.interests.join(', ')); setAdminView(false)
    } catch (e) { setToken(''); setError((e as Error).message) }
    finally { setBusy(false) }
  }

  async function open(resource: Resource) {
    setBusy(true); setError('')
    try {
      const [session, progress, feedback] = await Promise.all([
        api<{session_id: string}>('/resources/' + resource.id + '/sessions', { method: 'POST' }),
        api<Progress>('/resources/' + resource.id + '/progress'),
        api<Feedback>('/resources/' + resource.id + '/feedback'),
      ])
      const access = resource.kind === 'file' && !resource.url.includes('localhost:9010')
        ? { url: resource.url }
        : await api<{ url: string }>('/resources/' + resource.id + '/access-url')
      if (!access.url) throw new Error('This resource has no playable media URL yet.')
      const opened = { ...resource, url: access.url }
      setSelection({ resource: opened, sessionId: session.session_id, progress, feedback })
      const nextHistory = [resource.id, ...visited.filter(id => id !== resource.id)].slice(0, 100)
      setVisited(nextHistory)
      try { localStorage.setItem('learntube-history', JSON.stringify(nextHistory)) } catch { /* history is still available for this session */ }
      setSection('Watch')
      setRevision(v => v + 1)
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }

  async function updateFeedback(value: Feedback, resourceId?: string) {
    const id = resourceId || selection?.resource.id
    if (!id) return
    try {
      const current = resourceId ? await api<Feedback>(`/resources/${id}/feedback`) : selection?.feedback
      const next = { favorite: value.favorite, useful: value.useful === null && resourceId ? current?.useful ?? null : value.useful }
      await api(`/resources/${id}/feedback`, { method: 'PUT', body: JSON.stringify(next) })
      if (!resourceId) setSelection(item => item ? { ...item, feedback: next } : item)
      setSaved(previous => next.favorite ? [...new Set([...previous, id])] : previous.filter(item => item !== id))
      setRevision(v => v + 1)
    } catch (e) { setError((e as Error).message) }
  }

  async function logout() {
    try { await api('/auth/logout', { method: 'POST' }) } catch { /* clear the local session either way */ }
    setToken(''); setUser(null); setSelection(null); setAdminView(false); setSaved([]); setItems([]); setRecommendations([]); setError('')
  }

  async function saveInterests(event: React.FormEvent) {
    event.preventDefault(); setError(''); setNotice('')
    try {
      const data = await api<{ interests: string[] }>('/me/profile', { method: 'PATCH', body: JSON.stringify({ interests: interests.split(',').map(s => s.trim()).filter(Boolean) }) })
      setUser(current => current ? { ...current, interests: data.interests } : current)
      setNotice('Preferences saved. Recommendations are refreshing.')
      setRevision(v => v + 1)
    } catch (e) { setError((e as Error).message) }
  }

  function selectSection(value: string) {
    setSection(value); setAdminView(false)
    if (value !== 'Watch') setSelection(null)
    if (['Home', 'Saved', 'History', 'Recommended', 'Videos', 'Documents'].includes(value)) setQuery('')
    if (value === 'Videos') { setTopic('Vidéos'); setKind('video'); setFilterTopic('') }
    else if (value === 'Documents') { setTopic('Documents'); setKind('file'); setFilterTopic('') }
    else { setKind(''); setFilterTopic(''); if (['Home', 'Saved', 'History', 'Search'].includes(value)) setTopic('Tout'); if (value === 'Recommended') setTopic('Recommandé') }
  }

  const card = (resource: Recommendation | Resource, position?: number) => <article className="yt-card" key={resource.id}>
    <button className="yt-thumb" onClick={() => void open(resource)} disabled={busy} aria-label={`Open ${resource.title}`}>
      <img src={coverFor(resource)} alt="" loading="lazy" />
      <span className="yt-play">▶</span>
      <span className="yt-duration">{resource.kind === 'video' ? `${Math.max(1, Math.round(resource.duration / 60))} min` : 'PDF'}</span>
      {typeof position === 'number' && <span className="yt-rank">#{position + 1}</span>}
    </button>
    <div className="yt-card-copy"><span className="yt-avatar">{resource.topic.slice(0, 1).toUpperCase()}</span><div className="yt-card-meta"><button className="yt-title" onClick={() => void open(resource)}>{resource.title}</button><p>{resource.topic} · {resource.level}</p><p>{resource.description}</p>{resource.reason && <small className="yt-reason">✦ {resource.reason}</small>}</div><button className="yt-more" title={saved.includes(resource.id) ? 'Remove from saved' : 'Save resource'} aria-label={saved.includes(resource.id) ? 'Remove from saved' : 'Save resource'} aria-pressed={saved.includes(resource.id)} onClick={() => void updateFeedback({ favorite: !saved.includes(resource.id), useful: null }, resource.id)}>{saved.includes(resource.id) ? '♥' : '♡'}</button></div>
  </article>

  if (!user) return <div className="yt-login-shell"><div className="yt-login-brand"><span>▶</span>LearnTube</div><section className="yt-login"><p className="yt-overline">YOUR LEARNING CHANNEL</p><h1>Learn something<br/><em>worth sharing.</em></h1><p>Sign in to explore your learning feed, pick up where you left off, and get recommendations tuned to you.</p>{error && <p className="yt-error" role="alert">{error}</p>}<form onSubmit={login}><label>Email address<input name="email" type="email" autoComplete="username" required /></label><label>Password<input name="password" type="password" autoComplete="current-password" required /></label><button className="yt-red-button" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button></form><small>Use the learner or administrator credentials configured for this project.</small></section></div>

  return <div className="yt-app">
    <header className="yt-topbar"><button className="yt-icon-button" aria-label="Toggle navigation" onClick={() => document.body.classList.toggle('yt-nav-collapsed')}>☰</button><button className="yt-logo" onClick={() => selectSection('Home')}><span>▶</span>LearnTube</button><form className="yt-search" onSubmit={e => { e.preventDefault(); selectSection('Search') }}><input aria-label="Search" placeholder="Search learning videos and resources" value={query} onChange={e => setQuery(e.target.value)} /><button aria-label="Search">⌕</button></form><div className="yt-top-actions">{user.role === 'admin' && <button className="yt-admin-link" onClick={() => { setAdminView(!adminView); setSelection(null); setSection('Home') }}>{adminView ? '← Learner view' : 'Admin studio'}</button>}<span className="yt-user-avatar" title={user.email}>{user.email[0].toUpperCase()}</span><button className="yt-signout" onClick={() => void logout()}>Sign out</button></div></header>
    <aside className="yt-sidebar"><button className={section === 'Home' ? 'active' : ''} onClick={() => selectSection('Home')}><span>⌂</span>Home</button><button className={section === 'Recommended' ? 'active' : ''} onClick={() => selectSection('Recommended')}><span>✦</span>Recommended</button><button className={section === 'Videos' ? 'active' : ''} onClick={() => selectSection('Videos')}><span>▣</span>Videos</button><button className={section === 'Documents' ? 'active' : ''} onClick={() => selectSection('Documents')}><span>▤</span>Documents</button><hr/><button className={section === 'History' ? 'active' : ''} onClick={() => selectSection('History')}><span>◷</span>History</button><button className={section === 'Saved' ? 'active' : ''} onClick={() => selectSection('Saved')}><span>♡</span>Saved</button><hr/><div className="yt-sidebar-caption">YOUR CHANNEL</div><p className="yt-sidebar-user">{user.email}</p><small>Signals personalize your feed. You control your interests and feedback.</small><button className="yt-sidebar-admin" onClick={() => user.role === 'admin' ? setAdminView(value => !value) : document.getElementById('yt-preferences')?.scrollIntoView({ behavior: 'smooth' })}>{user.role === 'admin' ? (adminView ? '← Learner feed' : '⚙ Open admin studio') : 'Learning profile'}</button></aside>
    <main className="yt-main">
      {error && <div className="yt-error" role="alert">{error}<button onClick={() => setError('')}>×</button></div>}
      {adminView && user.role === 'admin' ? <div className="yt-admin-shell"><div className="yt-admin-heading"><div><p className="yt-overline">CREATOR STUDIO</p><h1>Learning analytics & content</h1><p>Manage learning resources and monitor how people engage with them.</p></div></div><Admin onChange={() => setRevision(v => v + 1)} /></div> : <>
        {selection && section === 'Watch' ? <div className="yt-watch-layout"><section className="yt-player-card"><button className="yt-back" onClick={() => { setSelection(null); setSection('Home') }}>← Back to feed</button><h1>{selection.resource.title}</h1><p className="yt-watch-topic">{selection.resource.topic} · {selection.resource.level}</p>{selection.resource.kind === 'video' ? <VideoPlayer key={selection.sessionId} resource={selection.resource} sessionId={selection.sessionId} initial={selection.progress} onProgress={p => setSelection(current => current?.sessionId === selection.sessionId ? { ...current, progress: p } : current)} /> : <a className="yt-red-button yt-open-file" href={selection.resource.url} target="_blank" rel="noreferrer" onClick={() => void api('/events/batch', { method: 'POST', body: JSON.stringify({ events: [{ schema_version: 1, event_id: crypto.randomUUID(), session_id: selection.sessionId, sequence: 1, resource_id: selection.resource.id, event_type: 'resource_download', occurred_at: new Date().toISOString(), position_seconds: 0, payload: {} }] }) }).catch(e => setError(e.message))}>Open document ↗</a>}
          <div className="yt-watch-progress"><progress max="1" value={selection.progress.coverage} /><span>{Math.round(selection.progress.coverage * 100)}% watched · {selection.progress.event_count} interactions recorded</span></div><div className="yt-watch-actions"><button aria-pressed={selection.feedback.favorite} onClick={() => void updateFeedback({ ...selection.feedback, favorite: !selection.feedback.favorite })}>{selection.feedback.favorite ? '♥ Saved' : '♡ Save'}</button><button aria-pressed={selection.feedback.useful === true} onClick={() => void updateFeedback({ ...selection.feedback, useful: true })}>👍 Useful</button><button aria-pressed={selection.feedback.useful === false} onClick={() => void updateFeedback({ ...selection.feedback, useful: false })}>👎 Not for me</button><span>{selection.resource.description}</span></div></section><aside className="yt-next-panel"><p className="yt-overline">UP NEXT</p><h2>Picked for you</h2>{recommendations.filter(r => r.id !== selection.resource.id).slice(0, 6).map((r, i) => <button key={r.id} className="yt-next-row" onClick={() => void open(r)}><img src={coverFor(r)} alt=""/><span><strong>{r.title}</strong><small>{r.topic} · {r.reason || 'Recommended'}</small></span></button>)}</aside></div> : <>
          <div className={`yt-welcome yt-page-${section.toLowerCase()}`}><div><p className="yt-overline">{section === 'Videos' ? 'WATCH AND LEARN' : section === 'Documents' ? 'READ AND EXPLORE' : section === 'Recommended' ? 'PICKED FOR YOUR INTERESTS' : section === 'Saved' ? 'YOUR PERSONAL LIBRARY' : section === 'History' ? 'CONTINUE WHERE YOU LEFT OFF' : 'YOUR PERSONALIZED LEARNING FEED'}</p><h1>{section === 'Saved' ? 'Saved for later' : section === 'History' ? 'Your learning history' : section === 'Search' ? 'Search results' : section === 'Videos' ? 'Learning videos' : section === 'Documents' ? 'Research and reading' : section === 'Recommended' ? 'Recommended for you' : 'Discover your next idea.'}</h1><p>{section === 'Videos' ? 'Browse video lessons and track real playback progress.' : section === 'Documents' ? 'Open useful papers and track document visits.' : section === 'Recommended' ? 'Recommendations are ranked from your interests and viewing signals.' : 'Recommendations adapt to the content you open, watch, revisit, and save.'}</p></div><span className="yt-welcome-mark">{section === 'Documents' ? '▤' : '▶'}</span></div>
          {section !== 'Videos' && section !== 'Documents' && <div className="yt-topic-bar">{topics.map(value => <button key={value} className={(topic === value || (value === 'Recommandé' && section === 'Recommended')) ? 'active' : ''} onClick={() => { setTopic(value); setSection(value === 'Recommandé' ? 'Recommended' : 'Home'); setQuery(''); if (value === 'Vidéos') setKind('video'); else if (value === 'Documents') setKind('file'); else setKind(''); setFilterTopic(['Analyse des interactions', 'Expérimentation', 'Recommandation'].includes(value) ? value : '') }}>{value}</button>)}</div>}
          {section === 'Recommended' && <section className="yt-recommendation-block"><div className="yt-section-title"><div><p className="yt-overline">BASED ON YOUR SIGNALS</p><h2>Recommended for you</h2></div><label>Recommendation model<select value={algorithm} onChange={e => setAlgorithm(e.target.value)}>{algorithms.map(a => <option key={a.id} value={a.id} disabled={!a.available}>{a.name}{a.available ? '' : ' · unavailable'}</option>)}</select></label></div><p className="yt-reco-description" role="status">{recommendationInfo}</p>{signals && <div className="yt-signal-row"><span><b>{signals.clicks}</b> opens</span><span><b>{Math.floor(signals.watch_seconds / 60)}</b> watch minutes</span><span><b>{signals.likes}</b> saved</span><span><b>{signals.interacted_resources}</b> resources explored</span></div>}<div className="yt-grid">{recommendations.slice(0, 6).map((r, i) => card(r, i))}</div></section>}
          {section === 'Home' && <><section className="yt-home-shelf"><div className="yt-section-title"><div><p className="yt-overline">PICK UP A NEW IDEA</p><h2>Featured videos <small className="yt-total-count">{pageCounts.videos} available</small></h2></div><button className="yt-shelf-link" onClick={() => selectSection('Videos')}>See all videos →</button></div><div className="yt-grid">{items.filter(r => r.kind === 'video').slice(0, 6).map(r => card(r))}</div></section><section className="yt-home-shelf"><div className="yt-section-title"><div><p className="yt-overline">READ SOMETHING USEFUL</p><h2>Featured documents <small className="yt-total-count">{pageCounts.documents} available</small></h2></div><button className="yt-shelf-link" onClick={() => selectSection('Documents')}>See all documents →</button></div><div className="yt-grid">{items.filter(r => r.kind === 'file').slice(0, 6).map(r => card(r))}</div></section></>}
          {(section === 'Videos' || section === 'Documents' || section === 'Saved' || section === 'History' || section === 'Search') && <section className="yt-feed-section"><div className="yt-section-title"><div><p className="yt-overline">{section === 'Saved' ? 'YOUR LIBRARY' : section === 'Videos' ? 'VIDEO LIBRARY' : section === 'Documents' ? 'DOCUMENT LIBRARY' : section === 'History' ? 'RECENTLY OPENED' : 'SEARCH RESULTS'}</p><h2>{section === 'Saved' ? 'Saved resources' : section === 'History' ? 'Recently explored' : section === 'Videos' ? `All videos (${pageCounts.videos})` : section === 'Documents' ? `All documents (${pageCounts.documents})` : 'Results'}</h2></div><span className="yt-count">{visibleItems.length} {section === 'Videos' ? 'videos' : section === 'Documents' ? 'documents' : 'resources'}</span></div>{(section === 'Videos' || section === 'Documents' || section === 'Search') && <div className="yt-library-tools"><input aria-label="Search this library" placeholder={`Search ${section === 'Search' ? 'catalog' : section.toLowerCase()}…`} value={query} onChange={e => setQuery(e.target.value)} /><select aria-label="Filter by topic" value={filterTopic} onChange={e => setFilterTopic(e.target.value)}><option value="">All topics</option>{topicChoices.map(value => <option key={value} value={value}>{value}</option>)}</select><select aria-label="Sort resources" value={sortOrder} onChange={e => setSortOrder(e.target.value)}><option value="title">Sort: title</option><option value="newest">Sort: newest</option></select></div>}<div className="yt-grid">{sortedVisibleItems.map(r => card(r))}</div>{!visibleItems.length && <div className="yt-empty"><span>⌕</span><h3>{section === 'Saved' ? 'Nothing saved yet' : 'No matching resources'}</h3><p>Explore a resource, save something useful, or try a different search.</p></div>}</section>}
          <section id="yt-preferences" className="yt-preferences"><div><p className="yt-overline">TUNE YOUR FEED</p><h2>Your learning interests</h2><p>Separate interests with commas. Likes and video engagement also shape suggestions.</p></div><form onSubmit={saveInterests}><input aria-label="Learning interests" value={interests} onChange={e => setInterests(e.target.value)} placeholder="recommendation, design, data…"/><button className="yt-red-button">Update interests</button></form>{notice && <small role="status">{notice}</small>}</section>
        </>}
      </>}
      <footer className="yt-footer">LearnTube · recommendations use declared interests and learning interactions. Viewing activity is experimental and does not measure understanding.</footer>
    </main>
  </div>
}
