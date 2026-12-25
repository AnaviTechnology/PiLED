let ws: WebSocket | null = null
let cb: ((msg: any) => void) | null = null

export function connectWs(onMessage: (msg: any) => void): void {
  cb = onMessage
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  const url = `${proto}://${location.host}/ws?client=piled`
  ws = new WebSocket(url)
  ws.onmessage = (ev) => {
    try { cb && cb(JSON.parse(ev.data)) } catch { /* ignore */ }
  }
  ws.onclose = () => { setTimeout(() => { if (cb) connectWs(cb) }, 2000) }
}

export function sendState(patch: Record<string, unknown>): void {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ cmd: 'state', patch }))
  }
}
