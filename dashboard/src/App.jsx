import { useState, useCallback } from 'react';
import { usePolling } from './hooks/usePolling';
import { getHealth } from './api';
import AuthGate from './components/AuthGate';
import Header from './components/Header';
import SimulationControl from './components/SimulationControl';
import TeamManagement from './components/TeamManagement';
import Leaderboard from './components/Leaderboard';
import ActivityOverview from './components/ActivityOverview';

export default function App() {
  const [apiKey, setApiKey] = useState(() => localStorage.getItem('fmf_admin_key'));
  const [activeTab, setActiveTab] = useState('control');

  const fetchHealth = useCallback(() => getHealth(), []);
  const { data: health } = usePolling(fetchHealth, 5000);
  const connected = !!health?.status;

  const handleSetKey = (key) => {
    localStorage.setItem('fmf_admin_key', key);
    setApiKey(key);
  };

  const handleLogout = () => {
    localStorage.removeItem('fmf_admin_key');
    setApiKey(null);
  };

  if (!apiKey) return <AuthGate onSubmit={handleSetKey} />;

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100">
      <Header
        activeTab={activeTab}
        onTabChange={setActiveTab}
        connected={connected}
        simulationState={health?.simulation_state}
        onLogout={handleLogout}
      />
      <main className="max-w-7xl mx-auto px-4 py-6">
        {activeTab === 'control' && <SimulationControl apiKey={apiKey} />}
        {activeTab === 'teams' && <TeamManagement apiKey={apiKey} />}
        {activeTab === 'leaderboard' && <Leaderboard apiKey={apiKey} />}
        {activeTab === 'overview' && <ActivityOverview apiKey={apiKey} />}
      </main>
    </div>
  );
}
