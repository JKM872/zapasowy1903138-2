// ============================================================================
// AppShell – persistent left navigation sidebar + clean top utility bar
// ============================================================================
'use client'

import { useSyncExternalStore, type ReactNode } from 'react'
import { Sidebar } from './Sidebar'
import { Header } from './Header'
import { LiveHeartbeatBar } from './LiveHeartbeatBar'
import { Footer } from './Footer'

const STORAGE_KEY = 'pickly-sidebar-collapsed'
const CHANGE_EVENT = 'pickly-sidebar-change'

function subscribeSidebar(cb: () => void) {
  window.addEventListener(CHANGE_EVENT, cb)
  window.addEventListener('storage', cb)
  return () => {
    window.removeEventListener(CHANGE_EVENT, cb)
    window.removeEventListener('storage', cb)
  }
}

function getSidebarSnapshot(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

function getSidebarServerSnapshot(): boolean {
  return false
}

export function AppShell({ children }: { children: ReactNode }) {
  const collapsed = useSyncExternalStore(
    subscribeSidebar,
    getSidebarSnapshot,
    getSidebarServerSnapshot,
  )

  const toggleSidebar = () => {
    const next = !getSidebarSnapshot()
    try {
      window.localStorage.setItem(STORAGE_KEY, next ? '1' : '0')
    } catch {
      // ignore storage restrictions
    }
    window.dispatchEvent(new Event(CHANGE_EVENT))
  }

  return (
    <div className="relative flex min-h-screen w-full overflow-x-clip">
      <Sidebar collapsed={collapsed} onToggle={toggleSidebar} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header collapsed={collapsed} onToggleSidebar={toggleSidebar} />
        <LiveHeartbeatBar />
        <main className="min-w-0 flex-1">{children}</main>
        <Footer />
      </div>
    </div>
  )
}
