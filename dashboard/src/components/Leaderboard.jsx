import { useState, useEffect, useCallback } from 'react';
import { usePolling } from '../hooks/usePolling';
import { getAdminScores, getAdminEvalScores } from '../api';

const RANK_STYLES = {
  1: 'text-yellow-400',
  2: 'text-gray-300',
  3: 'text-amber-600',
};

const RANK_LABELS = {
  1: '1st',
  2: '2nd',
  3: '3rd',
};

function ScoreBar({ value, max = 100, color = 'bg-cyan-500' }) {
  const pct = max > 0 ? Math.min((value / max) * 100, 100) : 0;
  return (
    <div className="w-full bg-gray-700/50 rounded-full h-1.5 mt-1">
      <div className={`${color} rounded-full h-1.5 transition-all duration-500`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export default function Leaderboard({ apiKey }) {
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [mode, setMode] = useState('live'); // 'live' or 'eval'

  const fetchScores = useCallback(() => getAdminScores(apiKey), [apiKey]);
  const { data: liveData } = usePolling(fetchScores, 5000);

  const fetchEvalScores = useCallback(() => getAdminEvalScores(apiKey), [apiKey]);
  const { data: evalData } = usePolling(fetchEvalScores, 5000);

  const scores = (mode === 'eval' ? evalData?.scores || [] : liveData?.scores || [])
    .sort((a, b) => b.total_score - a.total_score);

  useEffect(() => {
    const handler = () => setIsFullscreen(!!document.fullscreenElement);
    document.addEventListener('fullscreenchange', handler);
    return () => document.removeEventListener('fullscreenchange', handler);
  }, []);

  const toggleFullscreen = async () => {
    if (document.fullscreenElement) {
      await document.exitFullscreen();
    } else {
      await document.documentElement.requestFullscreen();
    }
  };

  const isEval = mode === 'eval';

  return (
    <div className={`space-y-4 ${isFullscreen ? 'p-8 bg-gray-950 min-h-screen' : ''}`}>
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <h2 className={`font-bold text-gray-100 ${isFullscreen ? 'text-3xl' : 'text-xl'}`}>
            {isEval ? 'Evaluation Leaderboard' : 'Live Leaderboard'}
          </h2>
          {isEval ? (
            <span className="flex items-center gap-1.5 text-xs text-purple-400">
              <span className="w-2 h-2 rounded-full bg-purple-400 animate-pulse" />
              EVAL
            </span>
          ) : (
            <span className="flex items-center gap-1.5 text-xs text-emerald-400">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
              LIVE
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <div className="flex rounded-lg border border-gray-700 overflow-hidden">
            <button
              onClick={() => setMode('live')}
              className={`px-4 py-2 text-sm font-medium transition-colors ${
                !isEval ? 'bg-gray-700 text-gray-100' : 'text-gray-400 hover:text-gray-200'
              }`}
            >
              Live
            </button>
            <button
              onClick={() => setMode('eval')}
              className={`px-4 py-2 text-sm font-medium transition-colors ${
                isEval ? 'bg-purple-700 text-purple-100' : 'text-gray-400 hover:text-gray-200'
              }`}
            >
              Eval
            </button>
          </div>
          <button
            onClick={toggleFullscreen}
            className="px-4 py-2 text-sm text-gray-400 hover:text-gray-200 hover:bg-gray-800 rounded-lg transition-colors"
          >
            {isFullscreen ? 'Exit Fullscreen' : 'Fullscreen'}
          </button>
        </div>
      </div>

      {scores.length === 0 ? (
        <div className="text-center py-16 text-gray-500">
          {isEval
            ? 'No evaluation scores yet. Teams need to submit to /evaluate/submit first.'
            : 'No scores yet. Start the simulation and wait for submissions.'}
        </div>
      ) : (
        <div className={`bg-gray-900 border rounded-xl overflow-hidden ${isEval ? 'border-purple-800/50' : 'border-gray-800'}`}>
          <table className="w-full">
            <thead>
              <tr className="border-b border-gray-700">
                <th className={`text-center px-4 py-4 text-xs font-semibold text-gray-400 uppercase tracking-wider ${isFullscreen ? 'text-sm' : ''}`}>Rank</th>
                <th className={`text-left px-4 py-4 text-xs font-semibold text-gray-400 uppercase tracking-wider ${isFullscreen ? 'text-sm' : ''}`}>Team</th>
                <th className={`text-center px-4 py-4 text-xs font-semibold text-gray-400 uppercase tracking-wider ${isFullscreen ? 'text-sm' : ''}`}>Total</th>
                <th className={`text-center px-4 py-4 text-xs font-semibold text-gray-400 uppercase tracking-wider ${isFullscreen ? 'text-sm' : ''}`}>Classification</th>
                <th className={`text-center px-4 py-4 text-xs font-semibold text-gray-400 uppercase tracking-wider ${isFullscreen ? 'text-sm' : ''}`}>Geolocation</th>
                <th className={`text-center px-4 py-4 text-xs font-semibold text-gray-400 uppercase tracking-wider ${isFullscreen ? 'text-sm' : ''}`}>Novelty</th>
                <th className={`text-center px-4 py-4 text-xs font-semibold text-gray-400 uppercase tracking-wider ${isFullscreen ? 'text-sm' : ''}`}>{isEval ? 'Attempts' : 'Submissions'}</th>
              </tr>
            </thead>
            <tbody>
              {scores.map((team, i) => {
                const rank = i + 1;
                const rankStyle = RANK_STYLES[rank] || 'text-gray-500';
                const isTop = rank <= 3;
                return (
                  <tr
                    key={team.team_id}
                    className={`border-b border-gray-800/50 transition-colors duration-300 ${
                      rank === 1 ? 'bg-yellow-500/5' : 'hover:bg-gray-800/30'
                    }`}
                  >
                    <td className={`text-center px-4 py-4 font-bold ${rankStyle} ${isFullscreen ? 'text-3xl' : 'text-xl'}`}>
                      {isTop ? RANK_LABELS[rank] : rank}
                    </td>
                    <td className={`px-4 py-4 font-semibold text-gray-100 ${isFullscreen ? 'text-2xl' : 'text-lg'}`}>
                      {team.team_name}
                    </td>
                    <td className="text-center px-4 py-4">
                      <span className={`font-bold ${isEval ? 'text-purple-400' : 'text-cyan-400'} ${isFullscreen ? 'text-3xl' : 'text-2xl'}`}>
                        {team.total_score.toFixed(1)}
                      </span>
                    </td>
                    <td className="text-center px-4 py-4">
                      <span className={`text-gray-300 ${isFullscreen ? 'text-xl' : 'text-sm'}`}>
                        {team.classification_score.toFixed(1)}
                      </span>
                      <ScoreBar value={team.classification_score} color="bg-blue-500" />
                    </td>
                    <td className="text-center px-4 py-4">
                      <span className={`text-gray-300 ${isFullscreen ? 'text-xl' : 'text-sm'}`}>
                        {team.geolocation_score.toFixed(1)}
                      </span>
                      <ScoreBar value={team.geolocation_score} color="bg-emerald-500" />
                    </td>
                    <td className="text-center px-4 py-4">
                      <span className={`text-gray-300 ${isFullscreen ? 'text-xl' : 'text-sm'}`}>
                        {team.novelty_detection_score.toFixed(1)}
                      </span>
                      <ScoreBar value={team.novelty_detection_score} color="bg-purple-500" />
                    </td>
                    <td className={`text-center px-4 py-4 text-gray-400 ${isFullscreen ? 'text-xl' : 'text-sm'}`}>
                      {isEval ? team.attempts : team.submissions_count}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
