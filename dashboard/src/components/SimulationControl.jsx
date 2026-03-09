import { useState, useCallback } from 'react';
import { usePolling } from '../hooks/usePolling';
import { getSimulationStatus, startSimulation, stopSimulation, resetSimulation, getEvaluationStatus, enableEvaluation, disableEvaluation } from '../api';
import StatusBadge from './StatusBadge';

function formatElapsed(seconds) {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function StatCard({ label, value, sub }) {
  return (
    <div className="bg-gray-800 border border-gray-700 rounded-xl p-4">
      <p className="text-xs text-gray-400 uppercase tracking-wider mb-1">{label}</p>
      <p className="text-2xl font-bold text-gray-100">{value}</p>
      {sub && <p className="text-xs text-gray-500 mt-1">{sub}</p>}
    </div>
  );
}

export default function SimulationControl({ apiKey }) {
  const [actionLoading, setActionLoading] = useState(null);
  const [actionError, setActionError] = useState(null);

  const fetchStatus = useCallback(() => getSimulationStatus(apiKey), [apiKey]);
  const { data: status, refetch } = usePolling(fetchStatus, 2000);

  const fetchEvalStatus = useCallback(() => getEvaluationStatus(apiKey), [apiKey]);
  const { data: evalStatus, refetch: refetchEval } = usePolling(fetchEvalStatus, 5000);

  const evalOpen = evalStatus?.evaluation_open ?? false;

  const handleAction = async (action, name) => {
    if (name === 'reset' && !window.confirm('Reset will clear all observations and submissions. Continue?')) {
      return;
    }
    setActionLoading(name);
    setActionError(null);
    try {
      await action(apiKey);
      await refetch();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setActionLoading(null);
    }
  };

  const handleEvalToggle = async () => {
    const action = evalOpen ? disableEvaluation : enableEvaluation;
    const name = evalOpen ? 'disable_eval' : 'enable_eval';
    if (evalOpen && !window.confirm('This will close evaluation submissions for all teams. Continue?')) {
      return;
    }
    if (!evalOpen && !window.confirm('This will open evaluation to all teams. They will be able to fetch the eval dataset and submit for grading. Continue?')) {
      return;
    }
    setActionLoading(name);
    setActionError(null);
    try {
      await action(apiKey);
      await refetchEval();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setActionLoading(null);
    }
  };

  const state = status?.state || 'stopped';

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-bold text-gray-100">Simulation Control</h2>

      <div className="flex items-center gap-3">
        <button
          onClick={() => handleAction(startSimulation, 'start')}
          disabled={state === 'running' || actionLoading}
          className="px-6 py-3 bg-emerald-600 hover:bg-emerald-500 disabled:bg-gray-700 disabled:text-gray-500 text-white font-semibold rounded-lg transition-colors"
        >
          {actionLoading === 'start' ? 'Starting...' : 'Start'}
        </button>
        <button
          onClick={() => handleAction(stopSimulation, 'stop')}
          disabled={state === 'stopped' || actionLoading}
          className="px-6 py-3 bg-red-600 hover:bg-red-500 disabled:bg-gray-700 disabled:text-gray-500 text-white font-semibold rounded-lg transition-colors"
        >
          {actionLoading === 'stop' ? 'Stopping...' : 'Stop'}
        </button>
        <button
          onClick={() => handleAction(resetSimulation, 'reset')}
          disabled={actionLoading}
          className="px-6 py-3 bg-amber-600 hover:bg-amber-500 disabled:bg-gray-700 disabled:text-gray-500 text-white font-semibold rounded-lg transition-colors"
        >
          {actionLoading === 'reset' ? 'Resetting...' : 'Reset'}
        </button>
      </div>

      {actionError && (
        <p className="text-red-400 text-sm">Error: {actionError}</p>
      )}

      {status && (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
          <StatCard label="State" value={<StatusBadge state={state} />} />
          <StatCard label="Elapsed" value={formatElapsed(status.elapsed_seconds || 0)} />
          <StatCard label="Ticks" value={status.tick_count?.toLocaleString() || '0'} />
          <StatCard
            label="Observations"
            value={status.total_observations_generated?.toLocaleString() || '0'}
          />
          <StatCard label="Emitters" value={status.active_emitters || 0} />
          <StatCard label="Receivers" value={status.active_receivers || 0} />
        </div>
      )}

      {/* Evaluation Toggle */}
      <div className={`border rounded-xl p-5 ${evalOpen ? 'bg-emerald-950/30 border-emerald-800/50' : 'bg-gray-900 border-gray-800'}`}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span className={`w-3 h-3 rounded-full ${evalOpen ? 'bg-emerald-500 animate-pulse' : 'bg-gray-600'}`} />
            <div>
              <h3 className="text-lg font-semibold text-gray-100">Graded Evaluation</h3>
              <p className="text-sm text-gray-400">
                {evalOpen
                  ? 'Evaluation is OPEN — teams can fetch the eval dataset and submit for grading.'
                  : 'Evaluation is LOCKED — teams cannot access eval endpoints.'}
              </p>
            </div>
          </div>
          <button
            onClick={handleEvalToggle}
            disabled={actionLoading}
            className={`px-6 py-3 font-semibold rounded-lg transition-colors ${
              evalOpen
                ? 'bg-red-600 hover:bg-red-500 text-white'
                : 'bg-emerald-600 hover:bg-emerald-500 text-white'
            } disabled:bg-gray-700 disabled:text-gray-500`}
          >
            {actionLoading === 'enable_eval' ? 'Opening...' :
             actionLoading === 'disable_eval' ? 'Closing...' :
             evalOpen ? 'Close Evaluation' : 'Open Evaluation'}
          </button>
        </div>
      </div>
    </div>
  );
}
