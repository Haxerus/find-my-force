import { useState, useCallback } from 'react';
import { usePolling } from '../hooks/usePolling';
import { getSimulationStatus, getTeams, getAdminScores, getGroundTruth } from '../api';
import StatusBadge from './StatusBadge';

function formatElapsed(seconds) {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function BigStatCard({ label, value, sub, accent = false }) {
  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
      <p className="text-xs text-gray-400 uppercase tracking-wider mb-2">{label}</p>
      <p className={`text-4xl font-bold ${accent ? 'text-cyan-400' : 'text-gray-100'}`}>{value}</p>
      {sub && <p className="text-sm text-gray-500 mt-2">{sub}</p>}
    </div>
  );
}

export default function ActivityOverview({ apiKey }) {
  const [gtLoading, setGtLoading] = useState(false);
  const [gtError, setGtError] = useState(null);

  const fetchStatus = useCallback(() => getSimulationStatus(apiKey), [apiKey]);
  const fetchTeams = useCallback(() => getTeams(apiKey), [apiKey]);
  const fetchScores = useCallback(() => getAdminScores(apiKey), [apiKey]);

  const { data: status } = usePolling(fetchStatus, 5000);
  const { data: teamsData } = usePolling(fetchTeams, 10000);
  const { data: scoresData } = usePolling(fetchScores, 10000);

  const teamCount = teamsData?.teams?.length || 0;
  const totalSubmissions = (scoresData?.scores || []).reduce(
    (sum, s) => sum + s.submissions_count, 0
  );

  const handleExportGroundTruth = async () => {
    setGtLoading(true);
    setGtError(null);
    try {
      const data = await getGroundTruth(apiKey);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `ground-truth-${new Date().toISOString().slice(0, 19).replace(/:/g, '-')}.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setGtError(err.message);
    } finally {
      setGtLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-bold text-gray-100">Activity Overview</h2>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <BigStatCard
          label="Teams Registered"
          value={`${teamCount} / 11`}
          sub={teamCount === 11 ? 'All teams registered' : `${11 - teamCount} remaining`}
        />
        <BigStatCard
          label="Total Observations"
          value={(status?.total_observations_generated || 0).toLocaleString()}
          accent
        />
        <BigStatCard
          label="Total Submissions"
          value={totalSubmissions.toLocaleString()}
          sub={teamCount > 0 ? `${Math.round(totalSubmissions / teamCount)} avg per team` : undefined}
        />
        <BigStatCard
          label="Uptime"
          value={formatElapsed(status?.elapsed_seconds || 0)}
          sub={status?.state ? <StatusBadge state={status.state} /> : undefined}
        />
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <BigStatCard label="Tick Count" value={(status?.tick_count || 0).toLocaleString()} />
        <BigStatCard label="Active Emitters" value={status?.active_emitters || 0} />
        <BigStatCard label="Active Receivers" value={status?.active_receivers || 0} />
        <BigStatCard
          label="Simulation State"
          value={status?.state || 'unknown'}
          sub={status?.started_at ? `Started: ${new Date(status.started_at).toLocaleTimeString()}` : 'Not started'}
        />
      </div>

      {/* Ground Truth Export */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-lg font-semibold text-gray-100">Ground Truth</h3>
            <p className="text-sm text-gray-400 mt-1">
              Export all observations with true signal types, affiliations, and emitter positions.
            </p>
          </div>
          <button
            onClick={handleExportGroundTruth}
            disabled={gtLoading}
            className="px-5 py-2.5 bg-gray-700 hover:bg-gray-600 disabled:bg-gray-800 disabled:text-gray-500 text-gray-200 font-semibold rounded-lg transition-colors text-sm"
          >
            {gtLoading ? 'Exporting...' : 'Export JSON'}
          </button>
        </div>
        {gtError && <p className="text-red-400 text-sm mt-3">Error: {gtError}</p>}
      </div>
    </div>
  );
}
