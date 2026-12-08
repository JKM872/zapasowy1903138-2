/**
 * PicklyPro 24/7 Cloudflare Cron Watchdog.
 *
 * GitHub Actions `schedule:` triggers have no SLA and can be delayed or dropped
 * during platform load spikes. `workflow_dispatch` executes within ~2 seconds.
 *
 * Deploy:
 *   cd cloudflare-scheduler
 *   npx wrangler secret put GH_WORKFLOW_TOKEN   # Fine-grained PAT: Actions Read & Write
 *   npx wrangler deploy
 */
export interface Env {
  GITHUB_REPO: string
  WORKFLOW_FILE: string
  GH_WORKFLOW_TOKEN: string
}

const MIN_GAP_MS = 90 * 60 * 1000 // 90 minutes dedup window

export default {
  async scheduled(_event: ScheduledEvent, env: Env, _ctx: ExecutionContext): Promise<void> {
    if (!env.GH_WORKFLOW_TOKEN) {
      console.error('GH_WORKFLOW_TOKEN secret not configured')
      return
    }
    const headers = {
      Authorization: `Bearer ${env.GH_WORKFLOW_TOKEN}`,
      Accept: 'application/vnd.github+json',
      'User-Agent': 'picklypro-scheduler/1.0',
      'X-GitHub-Api-Version': '2022-11-28',
    }
    const base = `https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/${env.WORKFLOW_FILE}`

    // Skip dispatch if a run is already active or started within the last 90 minutes.
    const runsResp = await fetch(`${base}/runs?per_page=3`, { headers })
    if (runsResp.ok) {
      const data = (await runsResp.json()) as {
        workflow_runs?: { status?: string; created_at?: string }[]
      }
      const now = Date.now()
      for (const run of data.workflow_runs ?? []) {
        if (run.status === 'in_progress' || run.status === 'queued') {
          console.log(`Skipping dispatch: ${env.WORKFLOW_FILE} is already ${run.status}`)
          return
        }
        if (run.created_at && now - Date.parse(run.created_at) < MIN_GAP_MS) {
          console.log(`Skipping dispatch: ${env.WORKFLOW_FILE} ran at ${run.created_at}`)
          return
        }
      }
    }

    const dispResp = await fetch(`${base}/dispatches`, {
      method: 'POST',
      headers: { ...headers, 'Content-Type': 'application/json' },
      body: JSON.stringify({ ref: 'main', inputs: { sport: 'all' } }),
    })
    console.log(`Dispatched ${env.WORKFLOW_FILE}: HTTP ${dispResp.status}`)
  },
}
