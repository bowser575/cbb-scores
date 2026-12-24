import { ChevronDown, WifiSlash } from '../components/icons'
import { Page } from '../components/Page'
import { RowsSkeleton } from '../components/Skeleton'
import { Empty, Menu, Row, Section, TeamLogo } from '../components/ui'
import { useAddress } from '../lib/address'
import { standings, type ConferenceStandings } from '../lib/espn'
import { Season } from '../lib/format'
import { useFavorites, useResource, useStored } from '../lib/hooks'

/** The ACC, when nothing else picks a conference. */
const DEFAULT_CONFERENCE = '2'

export function StandingsPage() {
  const [params, setAddress] = useAddress()
  const season = Season.all.find((y) => String(y) === params.get('season')) ?? Season.current
  const [stored, setStored] = useStored<string | null>('standings-conference', null)
  const setConference = (id: string) => {
    setStored(id)
    setAddress({ conf: id })
  }
  const favorites = useFavorites()
  const { data, error, reload } = useResource(`standings|${season}`, () => standings(season))

  // Until a conference is picked, show the first starred team's.
  const starredConference = data?.find((c) => c.teams.some((t) => favorites.ids.includes(t.teamId)))?.id
  const wanted = [params.get('conf'), stored, starredConference, DEFAULT_CONFERENCE]
  const conference = wanted.map((id) => data?.find((c) => c.id === id)).find(Boolean) ?? data?.[0]
  const items = [...(data ?? [])].sort((a, b) => a.short.localeCompare(b.short)).map((c) => ({ value: c.id, label: c.short }))

  return (
    <Page wide
      title={conference?.short ?? 'Standings'}
      heading={
        items.length > 0 && conference && (
          <Menu items={items} value={conference.id} onChange={setConference} label={`${conference.short}, change conference`} className="title-menu">
            {conference.short} <ChevronDown />
          </Menu>
        )
      }
      subtitle={conference?.name ?? ' '}
      large
    >
      <div className="chip-row">
        <Menu
          items={Season.all.map((y) => ({ value: y, label: Season.label(y) }))}
          value={season}
          onChange={(y) => setAddress({ season: y === Season.current ? null : String(y) })}
          label="Season"
          className={`chip ${season === Season.current ? '' : 'on'}`}
        >
          {Season.label(season)} <ChevronDown />
        </Menu>
      </div>
      {conference ? (
        <Table conference={conference} starred={favorites.ids} />
      ) : error ? (
        <Empty icon={<WifiSlash />} title="Couldn't Load Standings" message="Check your connection and try again." action={{ label: 'Retry', onClick: reload }} />
      ) : data ? (
        <Empty title="No Standings" message={`No standings for ${Season.label(season)}.`} />
      ) : (
        <RowsSkeleton rows={16} height={48} />
      )}
    </Page>
  )
}

function Table({ conference, starred }: { conference: ConferenceStandings; starred: string[] }) {
  return (
    <>
      <Section plain>
        <div className="row standings-row standings-head" aria-hidden>
          <span className="rank-number">#</span>
          <span className="standings-team">Team</span>
          <span className="standings-num">Conf</span>
          <span className="standings-num gb">GB</span>
          <span className="standings-num">Ovr</span>
          <span className="standings-num standings-wide">Home</span>
          <span className="standings-num standings-wide">Away</span>
          <span className="standings-num streak">Strk</span>
        </div>
        {conference.teams.map((t, i) => (
          <Row key={t.teamId} to={`/standings/team/${t.teamId}`} state={{ back: conference.short }} className={`standings-row ${starred.includes(t.teamId) ? 'starred' : ''}`}>
            <span className="rank-number">{i + 1}</span>
            <TeamLogo id={t.teamId} size={22} />
            <span className="standings-team title">{t.name}</span>
            <span className="standings-num strong">{t.conference || '0-0'}</span>
            <span className="standings-num gb">{t.gamesBehind === '0' || !t.gamesBehind ? '–' : t.gamesBehind}</span>
            <span className="standings-num">{t.overall || '0-0'}</span>
            <span className="standings-num standings-wide">{t.home}</span>
            <span className="standings-num standings-wide">{t.road}</span>
            <span className={`standings-num streak ${t.streak.startsWith('W') ? 'win' : t.streak.startsWith('L') ? 'loss' : ''}`}>{t.streak || '–'}</span>
          </Row>
        ))}
      </Section>
      <p className="torvik-credit">GB is games behind the conference leader. Standings from ESPN.</p>
    </>
  )
}
