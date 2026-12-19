import test from 'node:test'
import assert from 'node:assert/strict'

const topicFilter = (topic, kind = '') => ({
  topic: ['Analyse des interactions', 'Expérimentation', 'Recommandation'].includes(topic) ? topic : '',
  kind: topic === 'Vidéos' ? 'video' : topic === 'Documents' ? 'file' : kind,
})
const historyAfterOpen = (resourceId, previous) => [resourceId, ...previous.filter(id => id !== resourceId)].slice(0, 100)
const keepUsefulOnSave = (existing, favorite) => ({ favorite, useful: existing?.useful ?? null })

test('dedicated home, recommended, videos, and documents pages choose isolated content', () => {
  const pageItems = (section, videos, documents, recommended) => ({
    Home: [...videos.slice(0, 6), ...documents.slice(0, 6)],
    Recommended: recommended,
    Videos: videos,
    Documents: documents,
  })[section]
  const videos = [{ id: 'video-a' }, { id: 'video-b' }]
  const documents = [{ id: 'doc-a' }]
  const recommended = [{ id: 'video-b' }]
  assert.deepEqual(pageItems('Home', videos, documents, recommended).map(x => x.id), ['video-a', 'video-b', 'doc-a'])
  assert.deepEqual(pageItems('Recommended', videos, documents, recommended).map(x => x.id), ['video-b'])
  assert.deepEqual(pageItems('Videos', videos, documents, recommended).map(x => x.id), ['video-a', 'video-b'])
  assert.deepEqual(pageItems('Documents', videos, documents, recommended).map(x => x.id), ['doc-a'])
})

test('topic chips select actual catalog topics and resource types', () => {
  assert.deepEqual(topicFilter('Analyse des interactions'), { topic: 'Analyse des interactions', kind: '' })
  assert.deepEqual(topicFilter('Expérimentation'), { topic: 'Expérimentation', kind: '' })
  assert.deepEqual(topicFilter('Recommandation'), { topic: 'Recommandation', kind: '' })
  assert.deepEqual(topicFilter('Vidéos'), { topic: '', kind: 'video' })
  assert.deepEqual(topicFilter('Documents'), { topic: '', kind: 'file' })
})

test('opening a resource records unique recent history', () => {
  assert.deepEqual(historyAfterOpen('video-2', ['video-1', 'video-2']), ['video-2', 'video-1'])
})

test('saving a resource preserves an existing usefulness rating', () => {
  assert.deepEqual(keepUsefulOnSave({ favorite: false, useful: true }, true), { favorite: true, useful: true })
  assert.deepEqual(keepUsefulOnSave(null, true), { favorite: true, useful: null })
})
