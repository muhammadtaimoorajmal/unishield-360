"use client";
import { useState, useEffect } from 'react';
import { apiFetch, apiUrl } from '@/lib/api';
import styles from './Violations.module.css';

type Violation = {
  id: number;
  type: string;
  camera_id: string;
  timestamp: string;
  details: string;
  confidence_score: number | null;
  status: string;
  snapshot_path: string | null;
  snapshot_url: string | null;
};

export default function ViolationsPage() {
  const [violations, setViolations] = useState<Violation[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const res = await apiFetch('/api/v1/violations');
        if (res.ok && active) {
          const data: Violation[] = await res.json();
          // This page is the review queue: only events still awaiting a decision.
          setViolations(data.filter(v => v.status === 'pending'));
        }
      } catch (error) {
        console.error("Failed to fetch violations", error);
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    // Poll every 5 seconds for new violations (push updates arrive in Module 21).
    const interval = setInterval(() => void load(), 5000);
    return () => {
      active = false;
      clearInterval(interval);
    };
  }, []);

  const handleAction = async (id: number, status: string) => {
    try {
      const res = await apiFetch(`/api/v1/violations/${id}/review?status=${status}`, { method: 'POST' });
      if (res.ok) setViolations(prev => prev.filter(v => v.id !== id));
    } catch (e) {
      console.error(e);
    }
  };

  return (
    <div className="animate-fade-in">
      <div className="flex justify-between items-end mb-8">
        <div>
          <h1 className="header-title mb-1">Policy Violations</h1>
          <p className="text-sm font-medium text-slate-400">Review pending incidents from all cameras</p>
        </div>
        <select title="Filter by violation type" className="bg-black/40 backdrop-blur-md border border-slate-700/50 text-white rounded-lg px-4 py-2 text-sm font-medium focus:outline-none focus:border-blue-500 transition-colors">
          <option>All Types</option>
          <option>Uniform Only</option>
          <option>Proximity Only</option>
        </select>
      </div>

      {loading ? (
        <div className="py-20 flex justify-center items-center">
          <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-blue-500"></div>
        </div>
      ) : (
        <div className={styles.violationGrid}>
          {violations.map(v => (
            <div key={v.id} className={styles.violationCard}>
              <div className={styles.cardHeader}>
                <span className={`badge ${v.type === 'uniform' ? 'badge-warning' : 'badge-danger'}`}>
                  {v.type === 'uniform' ? 'UNIFORM POLICY' : 'GENDER MIXING'}
                </span>
                <span className="text-xs font-mono text-slate-400 tracking-wider">
                  {new Date(v.timestamp).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit', second:'2-digit'})}
                </span>
              </div>
              
              <div className={styles.snapshot}>
                <div className="absolute top-3 left-3 bg-black/80 backdrop-blur-md px-2.5 py-1 rounded text-[10px] uppercase font-bold tracking-widest text-white z-10 border border-white/10 shadow-lg">
                  Conf: {v.confidence_score == null ? '--' : (v.confidence_score * 100).toFixed(0)}%
                </div>
                {v.snapshot_url ? (
                  // Evidence needs the session cookie; next/image would fetch it server-side without one.
                  // eslint-disable-next-line @next/next/no-img-element
                  <img 
                    src={apiUrl(v.snapshot_url)} 
                    alt="Violation Snapshot" 
                    className="w-full h-full object-cover"
                  />
                ) : (
                  <span className={styles.mockImgText}>[ CAMERA FEED OFFLINE ]</span>
                )}
              </div>

              <div className={styles.cardBody}>
                <div className={styles.detailBox}>
                  <span className={styles.detailBoxLabel}>Detected Infraction</span>
                  <span className={styles.detailBoxText}>{v.details}</span>
                </div>
                
                <div className="flex flex-col gap-2 mt-2">
                  <div className={styles.infoRow}>
                    <span className={styles.infoLabel}>Date</span>
                    <span className={styles.infoValue}>{new Date(v.timestamp).toLocaleDateString()}</span>
                  </div>
                  <div className={styles.infoRow}>
                    <span className={styles.infoLabel}>Source Node</span>
                    <span className={styles.infoValue}>{v.camera_id}</span>
                  </div>
                </div>
              </div>

              <div className={styles.cardActions}>
                <button onClick={() => handleAction(v.id, 'dismissed')} className="btn btn-danger">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="mr-2"><path d="M18 6L6 18M6 6l12 12"/></svg>
                  Dismiss
                </button>
                <button onClick={() => handleAction(v.id, 'confirmed')} className="btn btn-success">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="mr-2"><path d="M20 6L9 17l-5-5"/></svg>
                  Confirm
                </button>
              </div>
            </div>
          ))}

          {violations.length === 0 && (
            <div className="col-span-full py-20 flex flex-col items-center justify-center text-slate-500 bg-black/20 rounded-2xl border border-dashed border-slate-700/50">
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className="mb-4 opacity-50"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>
              <p className="text-lg font-medium text-white/70">No pending violations</p>
              <p className="text-sm mt-1">Campus is currently fully compliant.</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
