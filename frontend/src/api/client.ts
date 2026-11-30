export type DeviceType = 'router' | 'switch' | 'server'
export type DeviceStatus = 'online' | 'offline'

export interface Device {
  device_id: string
  name: string
  device_type: DeviceType
  ip_address: string
  status: DeviceStatus
  location: string | null
}

export interface DeviceCreate {
  device_id: string
  name: string
  device_type: DeviceType
  ip_address: string
  status: DeviceStatus
  location?: string | null
}

export interface StatusUpdate {
  status: DeviceStatus
}

export interface Alert {
  device_id: string
  message: string
  timestamp: string
}

export interface HealthResponse {
  status: string
}

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000').replace(/\/+$/, '')

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    credentials: 'include',
    headers: {
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...init?.headers,
    },
  })

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const detail = body && typeof body === 'object' && 'detail' in body && typeof body.detail === 'string'
      ? body.detail
      : `Request failed with status ${response.status}`
    throw new Error(detail)
  }

  return response.json() as Promise<T>
}

export const api = {
  health: () => request<HealthResponse>('/health'),
  listDevices: () => request<Device[]>('/devices'),
  listAlerts: () => request<Alert[]>('/alerts'),
  createDevice: (device: DeviceCreate) => request<Device>('/devices', {
    method: 'POST',
    body: JSON.stringify(device),
  }),
  updateStatus: (deviceId: string, status: DeviceStatus) => request<Device>(
    `/devices/${encodeURIComponent(deviceId)}/status`,
    { method: 'PATCH', body: JSON.stringify({ status } satisfies StatusUpdate) },
  ),
}