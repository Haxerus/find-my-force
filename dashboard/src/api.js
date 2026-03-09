const BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

async function apiFetch(path, apiKey, options = {}) {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers: {
      'X-API-Key': apiKey,
      'Content-Type': 'application/json',
      ...options.headers,
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status}: ${text}`);
  }
  return res.json();
}

// Admin - Simulation
export const startSimulation = (key) =>
  apiFetch('/admin/simulation/start', key, { method: 'POST' });

export const stopSimulation = (key) =>
  apiFetch('/admin/simulation/stop', key, { method: 'POST' });

export const resetSimulation = (key) =>
  apiFetch('/admin/simulation/reset', key, { method: 'POST' });

export const getSimulationStatus = (key) =>
  apiFetch('/admin/simulation/status', key);

// Admin - Teams
export const registerTeam = (key, teamName) =>
  apiFetch('/admin/teams', key, {
    method: 'POST',
    body: JSON.stringify({ team_name: teamName }),
  });

export const getTeams = (key) =>
  apiFetch('/admin/teams', key);

export const deleteTeam = (key, teamId) =>
  apiFetch(`/admin/teams/${teamId}`, key, { method: 'DELETE' });

// Admin - Evaluation toggle
export const enableEvaluation = (key) =>
  apiFetch('/admin/evaluation/enable', key, { method: 'POST' });

export const disableEvaluation = (key) =>
  apiFetch('/admin/evaluation/disable', key, { method: 'POST' });

export const getEvaluationStatus = (key) =>
  apiFetch('/admin/evaluation/status', key);

export const getAdminEvalScores = (key) =>
  apiFetch('/admin/evaluation/scores', key);

// Admin - Ground Truth & Scores
export const getGroundTruth = (key) =>
  apiFetch('/admin/ground-truth', key);

export const getAdminScores = (key) =>
  apiFetch('/admin/scores', key);

// Public - Health (no auth)
export const getHealth = () =>
  fetch(`${BASE_URL}/health`).then((r) => r.json());
