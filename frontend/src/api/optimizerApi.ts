import axios from 'axios'
import type { FulfillmentRequest, FulfillmentResponse, Preset } from '../types/api'

const http = axios.create({ baseURL: '/api/v1', timeout: 30_000 })

export const optimizerApi = {
  health: () => http.get<{ status: string }>('/health'),

  presets: () => http.get<{ presets: Preset[] }>('/presets'),

  optimize: (body: FulfillmentRequest) =>
    http.post<FulfillmentResponse>('/optimize-fulfillment', body),
}
