const website = import.meta.env.VITE_UMAMI_WEBSITE_ID?.trim()
export const configured = import.meta.env.PROD && location.hostname === 'cbbscores.app'
  && /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i.test(website ?? '')

const flag = 'umami.disabled'
export function excluded(): boolean | null {
  try {
    return !!localStorage.getItem(flag)
  } catch {
    return null
  }
}

export function setExcluded(value: boolean): boolean | null {
  try {
    if (value) localStorage.setItem(flag, '1')
    else localStorage.removeItem(flag)
    return excluded() === value ? value : null
  } catch {
    return null
  }
}

// Only send known routes. Drop the originating tab, searches, filters and share parameters.
export function pagePath(pathname: string) {
  if (/^\/(scores|players|rankings|standings|search)$/.test(pathname)) return pathname
  return /^\/[^/]+(\/(?:compare|(?:game|team|player)\/\d+))$/.exec(pathname)?.[1]
}

interface Visit {
  url: string
  title: string
  name?: string
  data?: Record<string, string>
}

interface Umami {
  track: (payload: Visit & { website: string; hostname: string; referrer: string; language: string; screen: string }) => Promise<void>
}

let tracker: Promise<Umami | undefined> | undefined
function loadTracker() {
  return new Promise<Umami | undefined>((resolve) => {
    const script = document.createElement('script')
    script.src = 'https://cloud.umami.is/script.js'
    script.dataset.websiteId = website
    // React Router owns navigation. Automatic tracking would include the raw hash.
    script.dataset.autoTrack = 'false'
    script.referrerPolicy = 'no-referrer'
    script.onload = () => resolve((window as Window & { umami?: Umami }).umami)
    script.onerror = () => resolve(undefined)
    document.head.append(script)
  })
}

let previous = ''
export async function track(visit: Visit) {
  if (!configured || excluded() !== false || navigator.doNotTrack === '1') return
  try {
    const umami = await (tracker ??= loadTracker())
    if (!umami || excluded() !== false) return
    const referrer = previous || (document.referrer ? new URL(document.referrer).origin : '')
    if (!visit.name) previous = visit.url
    await umami.track({
      ...visit, website, referrer, hostname: location.hostname,
      language: navigator.language, screen: `${screen.width}x${screen.height}`,
    })
  } catch {
    // Analytics may be blocked. Never interrupt the scoreboard.
  }
}
