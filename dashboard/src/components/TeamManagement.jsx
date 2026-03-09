import { useState, useCallback } from 'react';
import { usePolling } from '../hooks/usePolling';
import { getTeams, registerTeam, deleteTeam } from '../api';
import CopyButton from './CopyButton';

const NAME_PATTERN = /^[a-zA-Z0-9\s\-_]+$/;

export default function TeamManagement({ apiKey }) {
  const [teamName, setTeamName] = useState('');
  const [registering, setRegistering] = useState(false);
  const [error, setError] = useState(null);
  const [newTeam, setNewTeam] = useState(null);
  const [revealedKeys, setRevealedKeys] = useState({});

  const fetchTeams = useCallback(() => getTeams(apiKey), [apiKey]);
  const { data: teamsData, refetch } = usePolling(fetchTeams, 10000);

  const teams = teamsData?.teams || [];

  const handleRegister = async (e) => {
    e.preventDefault();
    const name = teamName.trim();
    if (!name) return;
    if (!NAME_PATTERN.test(name)) {
      setError('Team name can only contain letters, numbers, spaces, hyphens, and underscores');
      return;
    }
    setRegistering(true);
    setError(null);
    setNewTeam(null);
    try {
      const result = await registerTeam(apiKey, name);
      setNewTeam(result);
      setTeamName('');
      await refetch();
    } catch (err) {
      setError(err.message);
    } finally {
      setRegistering(false);
    }
  };

  const handleDelete = async (teamId, teamNameStr) => {
    if (!window.confirm(`Delete team "${teamNameStr}"? This cannot be undone.`)) return;
    try {
      await deleteTeam(apiKey, teamId);
      await refetch();
    } catch (err) {
      setError(err.message);
    }
  };

  const toggleReveal = (teamId) => {
    setRevealedKeys((prev) => ({ ...prev, [teamId]: !prev[teamId] }));
  };

  const maskKey = (key) => key.slice(0, 8) + '...' + key.slice(-4);

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-bold text-gray-100">Team Management</h2>

      <form onSubmit={handleRegister} className="flex items-end gap-3">
        <div className="flex-1">
          <label className="block text-sm font-medium text-gray-300 mb-1">Register New Team</label>
          <input
            type="text"
            value={teamName}
            onChange={(e) => setTeamName(e.target.value)}
            placeholder="Team name"
            maxLength={100}
            className="w-full px-4 py-2.5 bg-gray-800 border border-gray-700 rounded-lg text-gray-100 placeholder-gray-500 focus:outline-none focus:border-cyan-500"
          />
        </div>
        <button
          type="submit"
          disabled={registering || !teamName.trim()}
          className="px-6 py-2.5 bg-cyan-600 hover:bg-cyan-500 disabled:bg-gray-700 disabled:text-gray-500 text-white font-semibold rounded-lg transition-colors whitespace-nowrap"
        >
          {registering ? 'Registering...' : 'Register'}
        </button>
      </form>

      {error && <p className="text-red-400 text-sm">{error}</p>}

      {newTeam && (
        <div className="bg-emerald-900/30 border border-emerald-700/50 rounded-xl p-4">
          <p className="text-emerald-400 font-semibold mb-2">Team registered successfully!</p>
          <div className="flex items-center gap-2 text-sm">
            <span className="text-gray-400">API Key:</span>
            <code className="bg-gray-800 px-3 py-1 rounded text-cyan-400 font-mono text-xs">
              {newTeam.api_key}
            </code>
            <CopyButton text={newTeam.api_key} />
          </div>
        </div>
      )}

      <div className="bg-gray-900 border border-gray-800 rounded-xl overflow-hidden">
        <table className="w-full">
          <thead>
            <tr className="border-b border-gray-800">
              <th className="text-left px-4 py-3 text-xs font-semibold text-gray-400 uppercase tracking-wider">Team Name</th>
              <th className="text-left px-4 py-3 text-xs font-semibold text-gray-400 uppercase tracking-wider">ID</th>
              <th className="text-left px-4 py-3 text-xs font-semibold text-gray-400 uppercase tracking-wider">API Key</th>
              <th className="text-left px-4 py-3 text-xs font-semibold text-gray-400 uppercase tracking-wider">Created</th>
              <th className="text-right px-4 py-3 text-xs font-semibold text-gray-400 uppercase tracking-wider">Actions</th>
            </tr>
          </thead>
          <tbody>
            {teams.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-gray-500">
                  No teams registered yet
                </td>
              </tr>
            )}
            {teams.map((team) => (
              <tr key={team.team_id} className="border-b border-gray-800/50 hover:bg-gray-800/30">
                <td className="px-4 py-3 text-gray-200 font-medium">{team.team_name}</td>
                <td className="px-4 py-3 text-gray-400 font-mono text-xs">{team.team_id}</td>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <code className="text-xs font-mono text-gray-400">
                      {revealedKeys[team.team_id] ? team.api_key : maskKey(team.api_key)}
                    </code>
                    <button
                      onClick={() => toggleReveal(team.team_id)}
                      className="text-xs text-gray-500 hover:text-gray-300"
                    >
                      {revealedKeys[team.team_id] ? 'Hide' : 'Show'}
                    </button>
                    <CopyButton text={team.api_key} />
                  </div>
                </td>
                <td className="px-4 py-3 text-gray-400 text-xs">
                  {new Date(team.created_at).toLocaleTimeString()}
                </td>
                <td className="px-4 py-3 text-right">
                  <button
                    onClick={() => handleDelete(team.team_id, team.team_name)}
                    className="px-3 py-1 text-xs text-red-400 hover:text-red-300 hover:bg-red-900/30 rounded transition-colors"
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-gray-500">{teams.length} / 11 teams registered</p>
    </div>
  );
}
