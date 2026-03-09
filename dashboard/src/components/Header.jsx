import StatusBadge from './StatusBadge';

const TABS = [
  { id: 'control', label: 'Simulation' },
  { id: 'teams', label: 'Teams' },
  { id: 'leaderboard', label: 'Leaderboard' },
  { id: 'overview', label: 'Overview' },
];

export default function Header({ activeTab, onTabChange, connected, simulationState, onLogout }) {
  return (
    <header className="sticky top-0 z-50 bg-gray-900/95 backdrop-blur border-b border-gray-800">
      <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <div>
            <h1 className="text-lg font-bold text-gray-100 leading-tight">Find My Force</h1>
            <p className="text-xs text-gray-500">Admin Dashboard</p>
          </div>
          {simulationState && <StatusBadge state={simulationState} />}
        </div>

        <nav className="flex items-center gap-1">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              onClick={() => onTabChange(tab.id)}
              className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
                activeTab === tab.id
                  ? 'bg-gray-700 text-gray-100'
                  : 'text-gray-400 hover:text-gray-200 hover:bg-gray-800'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </nav>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 text-xs text-gray-400">
            <span className={`w-2 h-2 rounded-full ${connected ? 'bg-emerald-400' : 'bg-red-400'}`} />
            {connected ? 'Connected' : 'Disconnected'}
          </div>
          <button
            onClick={onLogout}
            className="px-3 py-1.5 text-xs text-gray-400 hover:text-gray-200 hover:bg-gray-800 rounded-lg transition-colors"
          >
            Disconnect
          </button>
        </div>
      </div>
    </header>
  );
}
