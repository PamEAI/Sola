import client from './client.js'

export interface CreateOntologyPayload {
  name: string
  namespace?: string
  description?: string
  instruction: string
  tool_ids?: string[]
}

export const ontologyApi = {
  list() {
    return client.get('/admin/ontologies').then(res => res.data)
  },
  create(payload: CreateOntologyPayload) {
    return client.post('/admin/ontologies', payload).then(res => res.data)
  },
  getSteps(ontologyId: string, processIri?: string) {
    const params: Record<string, string> = {}
    if (processIri) params.process_iri = processIri
    return client.get(`/admin/ontologies/${ontologyId}/steps`, { params }).then(res => res.data)
  },
  propose(ontologyId: string, instruction: string) {
    return client.post(`/admin/ontologies/${ontologyId}/propose`, { instruction }).then(res => res.data)
  },
  apply(ontologyId: string, changeId: string) {
    return client.post(`/admin/ontologies/${ontologyId}/apply`, { change_id: changeId }).then(res => res.data)
  },
  listChanges(ontologyId: string) {
    return client.get(`/admin/ontologies/${ontologyId}/changes`).then(res => res.data)
  },
  revert(ontologyId: string, changeId: string) {
    return client.post(`/admin/ontologies/${ontologyId}/revert`, { change_id: changeId }).then(res => res.data)
  },
  getChangeContent(ontologyId: string, changeId: string, side: 'before' | 'after') {
    return client.get(`/admin/ontologies/${ontologyId}/changes/${changeId}/content`, { params: { side } }).then(res => res.data)
  },
  metrics() {
    return client.get('/admin/ontology-metrics').then(res => res.data)
  },
}
