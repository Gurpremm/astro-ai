import React from 'react';
import { AlertTriangle, CheckCircle2, OctagonAlert } from 'lucide-react';

interface TrafficLightBadgeProps {
  status: 'GREEN' | 'AMBER' | 'RED';
}

export const TrafficLightBadge: React.FC<TrafficLightBadgeProps> = ({ status }) => {
  if (status === 'GREEN') {
    return (
      <span className="traffic-badge traffic-badge--green">
        <CheckCircle2 size={14} aria-hidden="true" />
        GREEN · Supportive
      </span>
    );
  }
  if (status === 'RED') {
    return (
      <span className="traffic-badge traffic-badge--red">
        <OctagonAlert size={14} aria-hidden="true" />
        RED · Caution
      </span>
    );
  }
  return (
    <span className="traffic-badge traffic-badge--amber">
      <AlertTriangle size={14} aria-hidden="true" />
      AMBER · Mixed
    </span>
  );
};
