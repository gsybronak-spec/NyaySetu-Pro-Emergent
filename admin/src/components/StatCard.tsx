interface StatCardProps {
  icon: string;
  label: string;
  value: number | string;
  subtitle?: string;
  color?: string;
  onClick?: () => void;
  active?: boolean;
  actionHint?: string;
}

export default function StatCard({ icon, label, value, subtitle, color, onClick, active, actionHint }: StatCardProps) {
  const displayVal = typeof value === 'number' ? value.toLocaleString('en-IN') : value;

  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        className={`stat-card stat-card-clickable ${active ? 'stat-card-active' : ''}`}
        style={color ? { borderTopColor: color } : undefined}
        aria-label={`${label}: ${displayVal}${subtitle ? `, ${subtitle}` : ''}. Click to view details`}
      >
        <div className="stat-card-icon" aria-hidden="true" style={color ? { background: color + '15', color } : undefined}>
          {icon}
        </div>
        <div className="stat-card-body">
          <div className="stat-card-value">{displayVal}</div>
          <div className="stat-card-label">{label}</div>
          {subtitle && <div className="stat-card-subtitle">{subtitle}</div>}
          <div className="stat-card-link">{actionHint || 'View details →'}</div>
        </div>
      </button>
    );
  }

  return (
    <div className="stat-card" style={color ? { borderTopColor: color } : undefined}>
      <div className="stat-card-icon" aria-hidden="true" style={color ? { background: color + '15', color } : undefined}>
        {icon}
      </div>
      <div className="stat-card-body">
        <div className="stat-card-value">{displayVal}</div>
        <div className="stat-card-label">{label}</div>
        {subtitle && <div className="stat-card-subtitle">{subtitle}</div>}
      </div>
    </div>
  );
}
