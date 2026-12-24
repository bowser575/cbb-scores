import { betResult, formatSpread, isUpset, lineLabel, statusText, type Game } from '../lib/espn'
import { projectionFor, type ModelFeed } from '../lib/model'
import { formatChance } from '../lib/torvik'
import { teamTint } from '../lib/colors'
import { Link } from './Link'
import { TeamLogo, UpsetBadge } from './ui'

/** Column headings by game state. A score takes the first column at tip-off and our numbers move over. */
const COLUMNS = {
  pre: ['Ours', 'Win', 'Line'],
  live: ['Score', 'Ours', 'Line'],
  final: ['Score', 'Ours', 'Covered'],
  off: ['', '', ''],
}

/** Upcoming games share a heading by tip-off time, the rest by state. */
const heading = (g: Game) => ({ pre: statusText(g), live: 'Live', final: 'Final', off: 'Called off' })[g.state]

/** Games in one table, two lines each. Expects them sorted by state, then time. */
export function GameList({ games, back, predictions, ours, lines }: {
  games: Game[]
  /** Name of this screen, for the game page's back button. */
  back: string
  predictions?: ModelFeed
  /** Whether to give our prediction and the betting line their columns. */
  ours: boolean
  lines: boolean
}) {
  const groups: { label: string; games: Game[] }[] = []
  for (const g of games) {
    const label = heading(g)
    const last = groups[groups.length - 1]
    if (last?.label === label) last.games.push(g)
    else groups.push({ label, games: [g] })
  }

  return (
    <div className={`slate two-up ${ours ? '' : 'no-ours'} ${lines ? '' : 'no-lines'}`}>
      {groups.map((group) => {
        const [first, second, third] = COLUMNS[group.games[0].state]
        const columns = (
          <>
            <span>{first === 'Ours' && !ours ? '' : first}</span>
            <span className="slate-ours">{second}</span>
            <span className="slate-line">{third}</span>
          </>
        )
        return (
          <section key={group.label}>
            <div className="slate-head">
              <div>
                <h3 className={group.games[0].state}>{group.label}</h3>
                {columns}
              </div>
              {/* Wide screens fit two games side by side; the second needs its own headings. */}
              {group.games.length > 1 && <div className="slate-head-2" aria-hidden><span />{columns}</div>}
            </div>
            <div className="slate-games">
              {group.games.map((g) => <GameLine key={g.id} game={g} back={back} predictions={predictions} />)}
            </div>
          </section>
        )
      })}
    </div>
  )
}

function GameLine({ game, back, predictions }: { game: Game; back: string; predictions?: ModelFeed }) {
  const { state, away, home, odds, neutral } = game
  const played = state === 'live' || state === 'final'
  const pick = state === 'off' ? null : projectionFor(game, home.id, predictions)
  const favorite = pick && (pick.chance >= 0.5 ? home : away)
  const chance = pick && formatChance(Math.max(pick.chance, 1 - pick.chance))
  const cover = betResult(game)?.cover
  const upset = isUpset(game)
  const awayLeads = Number(away.score) > Number(home.score)
  // "12:34 2nd", "OT", "Postponed": whatever the heading doesn't already say.
  const detail = state === 'pre' ? '' : statusText(game).replace(/^Final\/?/, '').replace(' - ', ' ')
  const tv = state === 'final' || state === 'off' ? '' : game.tv.split(', ')[0]

  const spread = (homeSide: boolean) => {
    if (odds?.spread == null || state === 'off') return ''
    const own = homeSide ? odds.spread : -odds.spread
    if (state === 'final') {
      if (cover === 'push') return homeSide ? 'Push' : ''
      return cover === (homeSide ? 'home' : 'away') ? formatSpread(own) : ''
    }
    // Only the favorite's side; a pick'em goes on the home team's.
    return own < 0 || (own === 0 && homeSide) ? formatSpread(own) : ''
  }

  const line = (homeSide: boolean) => {
    const team = homeSide ? home : away
    const ahead = state === 'final' ? team.winner : homeSide ? Number(home.score) > Number(away.score) : awayLeads
    const lead = played ? ahead : team === favorite
    // An upset is tagged on the team pulling it off, which moves the clock to the other row.
    const upsetHere = upset && homeSide !== awayLeads
    const detailHere = detail && homeSide === (upset && awayLeads)
    const predicted = pick && (homeSide ? pick.score : pick.oppScore)
    return (
      <div style={teamTint(team.id, team.color)} className={`slate-team tinted ${lead ? 'lead' : ''} ${state === 'final' && !lead ? 'lost' : ''}`}>
        <span className="slate-name">
          <TeamLogo id={team.id} size={22} />
          <b>{team.name}</b>
          {team.rank && <small>{team.rank}</small>}
          <span className="slate-aside">
            {upsetHere ? <UpsetBadge live={state === 'live'} />
              : detailHere ? <span className={state}>{detail}</span>
              : homeSide && tv}
          </span>
        </span>
        <span className={played ? 'slate-score' : 'slate-pick'}>{played ? team.score : (predicted ?? '–')}</span>
        <span className="slate-ours">{played ? predicted : team === favorite && chance}</span>
        <span className="slate-line">{spread(homeSide)}</span>
      </div>
    )
  }

  // Read aloud as sentences, since the column headings aren't tied to the numbers.
  const market = lineLabel(game)
  const label = [
    `${away.rank ? `Number ${away.rank} ` : ''}${away.name} ${neutral ? 'vs' : 'at'} ${home.rank ? `number ${home.rank} ` : ''}${home.name}`,
    played ? `${away.score} to ${home.score}, ${statusText(game)}` : statusText(game),
    upset && 'Upset',
    pick && `Our prediction: ${away.name} ${pick.oppScore}, ${home.name} ${pick.score}, ${favorite!.name} ${chance} to win`,
    market && state !== 'off' && `Betting line ${market}`,
    cover && (cover === 'push' ? 'Push' : `${game[cover].name} covered`),
    tv && `On ${tv}`,
    game.note,
  ].filter(Boolean).join('. ')

  return (
    <Link to={`/scores/game/${game.id}`} state={{ back, game }} className="slate-game" aria-label={label}>
      {game.note && <div className="slate-note">{game.note.replace("NCAA Men's Basketball Championship", 'NCAA Tournament')}</div>}
      {line(false)}
      {line(true)}
    </Link>
  )
}
