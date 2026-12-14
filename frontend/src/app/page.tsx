"use client";
import { useState } from 'react';
import styles from './Dashboard.module.css';

export default function Home() {
  const [stats] = useState({
    activeCameras: 1, // Webcam
    violationsToday: 0,
    attendanceRate: '--%',
  });

  type Alert = { id: number, type: string, location: string, time: string, level: string };
  const [recentAlerts] = useState<Alert[]>([]);

  return (
    <div className="animate-fade-in">
      <h1 className="header-title">Campus Overview</h1>
      
      <div className={styles.grid}>
        <div className={styles.statCard}>
          <div className={styles.statLabel}>Active Cameras</div>
          <div className={styles.statValue}>{stats.activeCameras}</div>
        </div>
        <div className={styles.statCard}>
          <div className={styles.statLabel}>Violations Today</div>
          <div className={styles.statValue}>{stats.violationsToday}</div>
        </div>
        <div className={styles.statCard}>
          <div className={styles.statLabel}>Avg Attendance</div>
          <div className={styles.statValue}>{stats.attendanceRate}</div>
        </div>
      </div>

      <div className={styles.section}>
        <h2 className={styles.sectionTitle}>Recent Live Alerts</h2>
        <div className={styles.alertList}>
          {recentAlerts.map(alert => (
            <div key={alert.id} className={`${styles.alertItem} ${alert.level === 'danger' ? styles.danger : ''}`}>
              <div>
                <strong>{alert.type} Violation</strong>
                <div className="text-sm text-gray-400 mt-1">Camera: {alert.location}</div>
              </div>
              <div className={styles.alertTime}>{alert.time}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
