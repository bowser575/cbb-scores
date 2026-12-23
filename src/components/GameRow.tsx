import { Link } from 'react-router-dom'
import { betResult, isUpset, lineLabel, statusText, type Game, type TeamSide } from '../lib/espn'
import { ChevronRight, TV } from './icons'
import { TeamLogo, UpsetBadge } from './ui'
import type { projectionFor } from '../lib/model'
import { formatChance } from '../lib/torvik'

export function GameRow({ game, to, back, card = false, prediction }: { game: Game; to: string; back: string; card?: boolean; /** Our projection from the away team's side. */ prediction?: ReturnType<typeof projectionFor> }) {
  const upset = isUpset(game)
  const played = game.state === 'live' || game.state === 'final'
  const line = lineLabel(game)
  const cover = betResult(game)?.cover

  const side = (t: TeamSide) => {
    const lost = game.state === 'final' && !t.winner
    return (
      <div className={`gr-team ${lost ? 'lost' : ''}`}>
        <TeamLogo id={t.id} size={card ? 32 : 28} />
        <span className="gr-name">{t.name}</span>
        {t.rank && <span className="gr-rank">{t.rank}</span>}
        {(card || played) && <span className="gr-score">{played ? t.score : '–'}</span>}
      </div>
    )
  }

  if (card) return (
    <Link to={to} state={{ back }} className={`score-card ${game.state}`}>
      <div className="score-card-top">
        <span className="score-card-state">
          {game.state === 'live' && <i />}
          {game.state === 'live' ? 'Live · ' : ''}{statusText(game)}
        </span>
        {upset && <UpsetBadge live={game.state === 'live'} />}
      </div>
      {side(game.away)}
      {side(game.home)}
      {prediction && game.state !== 'off' && (
        <div className="card-prediction">
          <span className="card-prediction-label">Our prediction</span>
          <span className="card-prediction-score">
            {game.away.abbr} {prediction.score} – {game.home.abbr} {prediction.oppScore}
          </span>
          <span className="card-prediction-chance">
            {prediction.chance >= 0.5
              ? `${game.away.abbr} ${formatChance(prediction.chance)}`
              : `${game.home.abbr} ${formatChance(1 - prediction.chance)}`} to win
          </span>
        </div>
      )}
      <div className="score-card-bottom">
        <span>{[game.tv?.split(', ')[0], game.note].filter(Boolean).join(' · ') || (game.state === 'final' ? 'Box score' : 'Game details')}</span>
        {line && <span>{line}</span>}
        {cover && <span>{cover === 'push' ? 'Push' : `${game[cover].abbr} covered`}</span>}
      </div>
    </Link>
  )

  return (
    <Link to={to} state={{ back }} className="row row-link game-row">
      <div className="gr-teams">
        {game.note && <div className="gr-note">{game.note}</div>}
        {side(game.away)}
        {side(game.home)}
      </div>
      <div className={`gr-status ${game.state}`}>
        <span className="gr-state">{statusText(game)}</span>
        {line && <span className="gr-line">{line}</span>}
        {cover && <span className="gr-cover">{cover === 'push' ? 'Push' : `${game[cover].abbr} covered`}</span>}
        {game.state !== 'final' && game.tv && (
          <span className="gr-tv">
            <TV />
            {game.tv.split(', ')[0]}
          </span>
        )}
        {upset && <UpsetBadge live={game.state === 'live'} />}
      </div>
      <ChevronRight className="chevron" />
    </Link>
  )
}
