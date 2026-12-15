"use client";
import { useState, useEffect } from 'react';
import { apiFetch } from '@/lib/api';
import styles from './Attendance.module.css';

// --- TYPES ---
type ScheduleSlot = { day_of_week: string; start_time: string; end_time: string };

type CourseForm = {
  course_code: string;
  name: string;
  type: string;
  gender_allocation: string;
  theory_credit_hours: number;
  lab_credit_hours: number;
  theory_weekly_hours: number;
  lab_weekly_hours: number;
  semester_weeks: number;
  semester_name: string;
  start_date: string;
  instructor: string;
  theory_schedule: ScheduleSlot[];
  lab_schedule: ScheduleSlot[];
};

/** One course row of GET /students/{id}/summary. */
type CourseSummary = {
  course: string;
  course_code: string;
  instructor: string;
  total_conducted: number;
  attended: number;
  absent: number;
  percentage: number;
  eligibility: string;
  pending_sessions: number;
};

type TrackingRow = { student: User; summary: CourseSummary };

type Course = {
  id: number;
  course_code: string;
  name: string;
  type: string;
  gender_allocation: string;
  theory_weekly_hours: number;
  lab_weekly_hours: number;
  semester_weeks: number;
  semester_name: string;
  start_date: string;
  instructor: string;
  theory_credit_hours: number;
  lab_credit_hours: number;
  theory_schedule: ScheduleSlot[];
  lab_schedule: ScheduleSlot[];
};

type User = {
  id: number;
  name: string;
  student_roll_no?: string;
  enrollment_type?: string;
};

type SessionRecord = {
  id: number;
  date: string;
  start_time: string;
  end_time: string;
  session_type: string;
  status: string;
};

type AttendanceRecord = {
  id: number;
  status: string;
  student: User;
};

export default function MasterAttendanceDashboard() {
  const calculateEndDate = (startDate: string, weeks: number) => {
    if (!startDate || !weeks) return 'Please select start date';
    const date = new Date(startDate);
    date.setDate(date.getDate() + (weeks * 7));
    return date.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });
  };

  const [activeCourse, setActiveCourse] = useState<Course | null>(null);
  const [courseTab, setCourseTab] = useState<'students' | 'attendance' | 'tracking'>('students');

  // Courses View
  const [courses, setCourses] = useState<Course[]>([]);
  const [showAddCourse, setShowAddCourse] = useState(false);
  const [editingCourseId, setEditingCourseId] = useState<number | null>(null);
  
  // Specific Course Data
  const [enrolledStudents, setEnrolledStudents] = useState<User[]>([]);
  const [courseSessions, setCourseSessions] = useState<SessionRecord[]>([]);
  const [selectedSessionId, setSelectedSessionId] = useState<number | null>(null);
  const [attendanceRecords, setAttendanceRecords] = useState<AttendanceRecord[]>([]);
  const [trackingData, setTrackingData] = useState<TrackingRow[]>([]);
  const [trackingTab, setTrackingTab] = useState<'theory' | 'lab'>('theory');
  const [trackingSearch, setTrackingSearch] = useState('');

  // Forms
  const [courseForm, setCourseForm] = useState<CourseForm>({
    course_code: '', name: '', type: 'theory', gender_allocation: 'mixed',
    theory_credit_hours: 3, lab_credit_hours: 0,
    theory_weekly_hours: 3, lab_weekly_hours: 0, semester_weeks: 16,
    semester_name: 'Fall 2026', start_date: '', instructor: '',
    theory_schedule: [
      { day_of_week: 'Monday', start_time: '09:00:00', end_time: '10:00:00' }
    ],
    lab_schedule: [
      { day_of_week: 'Tuesday', start_time: '14:00:00', end_time: '15:00:00' }
    ]
  });
  
  const [studentForm, setStudentForm] = useState({ name: '', roll_no: '', gender: 'male', enrollment_type: 'both' });

  // --- FETCHERS ---
  const fetchCourses = async () => {
    try {
      const res = await apiFetch('/api/v1/attendance_module/courses');
      if (res.ok) setCourses(await res.json());
    } catch (e) { console.error(e); }
  };

  const fetchCourseDetails = async (courseId: number) => {
    try {
      // Fetch students
      const stuRes = await apiFetch(`/api/v1/attendance_module/courses/${courseId}/students`);
      if (stuRes.ok) setEnrolledStudents(await stuRes.json());
      
      // Fetch sessions
      const sesRes = await apiFetch(`/api/v1/attendance_module/courses/${courseId}/sessions`);
      if (sesRes.ok) setCourseSessions(await sesRes.json());
    } catch (e) { console.error(e); }
  };

  const fetchSessionAttendance = async (sessionId: number) => {
    try {
      const res = await apiFetch(`/api/v1/attendance_module/sessions/${sessionId}/attendance`);
      if (res.ok) {
        setAttendanceRecords(await res.json());
        setSelectedSessionId(sessionId);
        if (activeCourse) {
          await loadTrackingData(activeCourse.id);
        }
      }
    } catch (e) { console.error(e); }
  };

  const loadTrackingData = async (courseId: number) => {
    try {
      const stuRes = await apiFetch(`/api/v1/attendance_module/courses/${courseId}/students`);
      if (stuRes.ok) {
        const students: User[] = await stuRes.json();
        const tracking = [];
        for (const s of students) {
          const sumRes = await apiFetch(`/api/v1/attendance_module/students/${s.id}/summary`);
          if (sumRes.ok) {
            const data: { courses: CourseSummary[] } = await sumRes.json();
            if (activeCourse?.type === 'combined') {
              const theorySummary = data.courses.find(c => c.course_code === activeCourse.course_code + '-T');
              if (theorySummary && (s.enrollment_type === 'both' || s.enrollment_type === 'theory')) {
                tracking.push({ student: s, summary: theorySummary });
              }
              const labSummary = data.courses.find(c => c.course_code === activeCourse.course_code + '-L');
              if (labSummary && (s.enrollment_type === 'both' || s.enrollment_type === 'lab')) {
                tracking.push({ student: s, summary: labSummary });
              }
            } else {
              const courseSummary = data.courses.find(c => c.course_code === activeCourse?.course_code);
              if (courseSummary) {
                tracking.push({ student: s, summary: courseSummary });
              }
            }
          }
        }
        setTrackingData(tracking);
      }
    } catch (e) { console.error(e); }
  };

  // --- EFFECTS ---
  useEffect(() => {
    const init = async () => {
      await fetchCourses();
    };
    init();
  }, []);

  useEffect(() => {
    const fetchTab = async () => {
      if (activeCourse) {
        if (courseTab === 'students' || courseTab === 'attendance') await fetchCourseDetails(activeCourse.id);
        if (courseTab === 'tracking') await loadTrackingData(activeCourse.id);
      }
    };
    fetchTab();
  }, [activeCourse, courseTab]); // eslint-disable-line react-hooks/exhaustive-deps

  // --- HANDLERS ---
  const handleScheduleChange = (type: 'theory' | 'lab', index: number, field: string, value: string) => {
    const newForm = { ...courseForm };
    const scheduleArray = type === 'theory' ? [...(newForm.theory_schedule || [])] : [...(newForm.lab_schedule || [])];
    
    if (scheduleArray[index]) {
      scheduleArray[index] = { ...scheduleArray[index], [field]: value };
    }
    
    if (type === 'theory') newForm.theory_schedule = scheduleArray;
    else newForm.lab_schedule = scheduleArray;
    
    setCourseForm(newForm);
  };

  const addScheduleRow = (type: 'theory' | 'lab') => {
    const newForm = { ...courseForm };
    if (type === 'theory') {
      newForm.theory_schedule = [...(newForm.theory_schedule || []), { day_of_week: 'Monday', start_time: '09:00:00', end_time: '10:00:00' }];
    } else {
      newForm.lab_schedule = [...(newForm.lab_schedule || []), { day_of_week: 'Tuesday', start_time: '14:00:00', end_time: '15:00:00' }];
    }
    setCourseForm(newForm);
  };

  const removeScheduleRow = (type: 'theory' | 'lab', index: number) => {
    const newForm = { ...courseForm };
    if (type === 'theory') {
      newForm.theory_schedule = newForm.theory_schedule.filter((_, i) => i !== index);
    } else {
      newForm.lab_schedule = newForm.lab_schedule.filter((_, i) => i !== index);
    }
    setCourseForm(newForm);
  };

  const handleAddCourse = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const payload = {
        ...courseForm,
        total_credit_hours: courseForm.theory_credit_hours + (courseForm.type === 'combined' ? courseForm.lab_credit_hours : 0),
        lab_credit_hours: courseForm.type === 'theory' ? 0 : courseForm.lab_credit_hours,
        lab_weekly_hours: courseForm.type === 'theory' ? 0 : courseForm.lab_weekly_hours,
        theory_schedule: courseForm.theory_schedule || [],
        lab_schedule: courseForm.type === 'theory' ? [] : (courseForm.lab_schedule || []),
      };
      
      if (editingCourseId) {
        const res = await apiFetch(`/api/v1/attendance_module/courses/${editingCourseId}`, {
          method: 'PUT', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
        if (res.ok) {
          setShowAddCourse(false);
          setEditingCourseId(null);
          fetchCourses();
          alert("Course updated successfully!");
        }
      } else {
        const res = await apiFetch('/api/v1/attendance_module/courses', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
        if (res.ok) {
          setShowAddCourse(false);
          fetchCourses();
          alert("Course created successfully! 16-week schedule auto-generated.");
        }
      }
    } catch (e) { console.error(e); }
  };

  const handleDeleteCourse = async (courseId: number, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!confirm("Are you sure you want to delete this course? All associated data will be lost.")) return;
    try {
      const res = await apiFetch(`/api/v1/attendance_module/courses/${courseId}`, {
        method: 'DELETE'
      });
      if (res.ok) fetchCourses();
    } catch (e) { console.error(e); }
  };

  const handleEnrollStudent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCourse) return;
    try {
      const payload = {
        course_id: activeCourse.id,
        student_name: studentForm.name,
        roll_no: studentForm.roll_no,
        enrollment_type: studentForm.enrollment_type
      };
      const res = await apiFetch('/api/v1/attendance_module/enrollments/auto', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        setStudentForm({ name: '', roll_no: '', gender: 'male', enrollment_type: 'both' });
        fetchCourseDetails(activeCourse.id);
        alert("Student enrolled successfully!");
      } else {
        alert("Failed to enroll student.");
      }
    } catch (e) { console.error(e); }
  };

  const handleDeleteEnrollment = async (studentId: number) => {
    if (!activeCourse) return;
    if (!confirm("Remove this student from the roster? This will delete their attendance records for this course.")) return;
    try {
      const res = await apiFetch(`/api/v1/attendance_module/enrollments/${activeCourse.id}/${studentId}`, {
        method: 'DELETE'
      });
      if (res.ok) fetchCourseDetails(activeCourse.id);
    } catch (e) { console.error(e); }
  };

  const markAttendance = async (recordId: number, status: string) => {
    try {
      const res = await apiFetch(`/api/v1/attendance_module/attendance/${recordId}?status=${status}`, { method: 'PUT' });
      if (res.ok) {
        setAttendanceRecords(prev => prev.map(r => r.id === recordId ? { ...r, status } : r));
      }
    } catch (e) { console.error(e); }
  };

  const submitAttendanceSession = async () => {
    if (!selectedSessionId) return;
    try {
      const res = await apiFetch(`/api/v1/attendance_module/sessions/${selectedSessionId}/status?status=completed`, { method: 'PUT' });
      if (res.ok) {
        alert("Attendance submitted and marked as completed.");
        if (activeCourse) fetchCourseDetails(activeCourse.id);
      }
    } catch (e) { console.error(e); }
  };

  const editAttendanceSession = async () => {
    if (!selectedSessionId) return;
    try {
      const res = await apiFetch(`/api/v1/attendance_module/sessions/${selectedSessionId}/status?status=pending`, { method: 'PUT' });
      if (res.ok) {
        if (activeCourse) fetchCourseDetails(activeCourse.id);
      }
    } catch (e) { console.error(e); }
  };

  // --- VIEWS ---
  if (!activeCourse) {
    return (
      <div className={styles.dashboardContainer}>
        <div className={styles.headerRow}>
          <div>
            <h1 className={styles.headerTitle}>Course Directory</h1>
            <p className={styles.headerSubtitle}>Manage attendance completely from within a course.</p>
          </div>
          <button onClick={() => { 
            if (showAddCourse) {
              setShowAddCourse(false);
              setEditingCourseId(null);
            } else {
              setCourseForm({
                course_code: '', name: '', type: 'theory', gender_allocation: 'mixed',
                theory_credit_hours: 3, lab_credit_hours: 0,
                theory_weekly_hours: 3, lab_weekly_hours: 0, semester_weeks: 16,
                semester_name: 'Fall 2026', start_date: '', instructor: '',
                theory_schedule: [],
                lab_schedule: []
              });
              setShowAddCourse(true);
            }
          }} className="btn btn-primary">
            {showAddCourse ? 'Cancel' : '+ Add New Course'}
          </button>
        </div>

        {showAddCourse && (
          <div className={styles.glassPanel}>
            <div className={styles.panelGlowBlue}></div>
            <h2 className={styles.panelTitle}>
              <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 6v6m0 0v6m0-6h6m-6 0H6"></path></svg>
              {editingCourseId ? 'Edit Course Requirements' : 'Add Course Requirements'}
            </h2>
            <form onSubmit={handleAddCourse}>
              <div className={styles.formGrid}>
                <div className={styles.inputGroup}>
                  <label className={styles.label}>Course Code</label>
                  <input required placeholder="e.g. CS-101" title="Course Code" className={styles.input} value={courseForm.course_code} onChange={e => setCourseForm({...courseForm, course_code: e.target.value})} />
                </div>
                <div className={styles.inputGroup}>
                  <label className={styles.label}>Course Name</label>
                  <input required placeholder="e.g. Database Systems" title="Course Name" className={styles.input} value={courseForm.name} onChange={e => setCourseForm({...courseForm, name: e.target.value})} />
                </div>
                <div className={styles.inputGroup}>
                  <label className={styles.label}>Instructor Name</label>
                  <input required placeholder="e.g. John Doe" title="Instructor" className={styles.input} value={courseForm.instructor} onChange={e => setCourseForm({...courseForm, instructor: e.target.value})} />
                </div>
              </div>

              <div className={styles.formSection} style={{ marginTop: '1.5rem', marginBottom: '1.5rem' }}>
                <div className={styles.inputGroup}>
                  <label className={`${styles.label} ${styles.labelBlue}`}>Course Type</label>
                  <select title="Course Type" className={styles.input} value={courseForm.type} onChange={e => setCourseForm({...courseForm, type: e.target.value, lab_weekly_hours: e.target.value === 'theory' ? 0 : courseForm.lab_weekly_hours, lab_credit_hours: e.target.value === 'theory' ? 0 : courseForm.lab_credit_hours})}>
                    <option value="theory">Theory Only</option>
                    <option value="combined">Theory + Lab</option>
                  </select>
                </div>
                <div className={styles.inputGroup}>
                  <label className={`${styles.label} ${styles.labelBlue}`}>Gender Allocation</label>
                  <select title="Gender Allocation" className={styles.input} value={courseForm.gender_allocation} onChange={e => setCourseForm({...courseForm, gender_allocation: e.target.value})}>
                    <option value="mixed">Both / Mixed</option>
                    <option value="male">Male Only</option>
                    <option value="female">Female Only</option>
                  </select>
                </div>
                <div className={styles.inputGroup}>
                  <label className={`${styles.label} ${styles.labelBlue}`}>Semester Duration</label>
                  <select title="Semester Weeks" className={styles.input} value={courseForm.semester_weeks} onChange={e => setCourseForm({...courseForm, semester_weeks: parseInt(e.target.value)})}>
                    <option value="8">8 Weeks</option>
                    <option value="12">12 Weeks</option>
                    <option value="16">16 Weeks</option>
                    <option value="20">20 Weeks</option>
                  </select>
                </div>
                <div className={styles.inputGroup}>
                  <label className={`${styles.label} ${styles.labelBlue}`}>Semester Start Date</label>
                  <input required type="date" title="Semester Start Date" className={styles.input} value={courseForm.start_date} onChange={e => setCourseForm({...courseForm, start_date: e.target.value})} />
                  {courseForm.start_date && (
                    <div style={{ marginTop: '0.75rem', fontSize: '0.75rem', color: '#cbd5e1', display: 'flex', alignItems: 'center' }}>
                      <svg style={{ width: '1rem', height: '1rem', marginRight: '0.5rem', color: '#10b981' }} fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"></path></svg>
                      <strong>Ends on:</strong>&nbsp;{calculateEndDate(courseForm.start_date, courseForm.semester_weeks)}
                    </div>
                  )}
                </div>
              </div>

              <div className={styles.formSection}>
                <div className={styles.workloadContainer}>
                  <h3 className={styles.workloadTitle}>
                    <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
                    Weekly Contact Hours
                  </h3>
                  <div className={styles.workloadRow}>
                    <div className={styles.workloadItem}>
                      <label className={styles.label}>Theory Hrs/Week</label>
                      <input required type="number" min="0" title="Theory Hrs/Week" className={`${styles.input} ${styles.inputCenter}`} value={courseForm.theory_weekly_hours} onChange={e => setCourseForm({...courseForm, theory_weekly_hours: parseInt(e.target.value)})} />
                    </div>
                    {courseForm.type === 'combined' && (
                      <div className={styles.workloadItem}>
                        <label className={`${styles.label} ${styles.labelPurple}`}>Lab Hrs/Week</label>
                        <input required type="number" min="0" title="Lab Hrs/Week" className={`${styles.input} ${styles.inputCenter} ${styles.inputPurple}`} value={courseForm.lab_weekly_hours} onChange={e => setCourseForm({...courseForm, lab_weekly_hours: parseInt(e.target.value)})} />
                      </div>
                    )}
                  </div>
                </div>

                <div className={styles.workloadContainer}>
                  <h3 className={styles.workloadTitle}>
                    <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0 3.42 3.42 0 001.946.806 3.42 3.42 0 013.138 3.138 3.42 3.42 0 00.806 1.946 3.42 3.42 0 010 4.438 3.42 3.42 0 00-.806 1.946 3.42 3.42 0 01-3.138 3.138 3.42 3.42 0 00-1.946.806 3.42 3.42 0 01-4.438 0 3.42 3.42 0 00-1.946-.806 3.42 3.42 0 01-3.138-3.138 3.42 3.42 0 00-.806-1.946 3.42 3.42 0 010-4.438 3.42 3.42 0 00.806-1.946 3.42 3.42 0 013.138-3.138z"></path></svg>
                    Credit Hours Allocation
                  </h3>
                  <div className={styles.workloadRow}>
                    <div className={styles.workloadItem}>
                      <label className={styles.label}>Theory Credits</label>
                      <input required type="number" min="0" title="Theory Credits" className={`${styles.input} ${styles.inputCenter} ${styles.inputEmerald}`} value={courseForm.theory_credit_hours} onChange={e => setCourseForm({...courseForm, theory_credit_hours: parseInt(e.target.value)})} />
                    </div>
                    {courseForm.type === 'combined' && (
                      <div className={styles.workloadItem}>
                        <label className={`${styles.label} ${styles.labelPurple}`}>Lab Credits</label>
                        <input required type="number" min="0" title="Lab Credits" className={`${styles.input} ${styles.inputCenter} ${styles.inputEmerald}`} value={courseForm.lab_credit_hours} onChange={e => setCourseForm({...courseForm, lab_credit_hours: parseInt(e.target.value)})} />
                      </div>
                    )}
                    <div className={styles.totalBadge}>
                      <span className={styles.totalLabel}>Total CH</span>
                      <div className={styles.totalValue}>{courseForm.theory_credit_hours + (courseForm.type === 'combined' ? courseForm.lab_credit_hours : 0)}</div>
                    </div>
                  </div>
                </div>

                <div className={styles.workloadContainer} style={{ marginTop: '1.5rem' }}>
                  <h3 className={styles.workloadTitle}>
                    <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
                    Theory Timetable Configuration
                  </h3>
                  {(courseForm.theory_schedule || []).map((schedule, idx) => (
                    <div key={`theory-${idx}`} style={{ display: 'flex', gap: '1rem', marginBottom: '1rem', alignItems: 'flex-end' }}>
                      <div className={styles.inputGroup} style={{ flex: 1 }}>
                        <label className={styles.label}>Class {idx + 1} Day</label>
                        <select className={styles.input} value={schedule.day_of_week} onChange={e => handleScheduleChange('theory', idx, 'day_of_week', e.target.value)}>
                          <option value="Monday">Monday</option>
                          <option value="Tuesday">Tuesday</option>
                          <option value="Wednesday">Wednesday</option>
                          <option value="Thursday">Thursday</option>
                          <option value="Friday">Friday</option>
                          <option value="Saturday">Saturday</option>
                          <option value="Sunday">Sunday</option>
                        </select>
                      </div>
                      <div className={styles.inputGroup} style={{ flex: 1 }}>
                        <label className={styles.label}>Start Time</label>
                        <input type="time" required className={styles.input} value={schedule.start_time} onChange={e => handleScheduleChange('theory', idx, 'start_time', e.target.value)} />
                      </div>
                      <div className={styles.inputGroup} style={{ flex: 1 }}>
                        <label className={styles.label}>End Time</label>
                        <input type="time" required className={styles.input} value={schedule.end_time} onChange={e => handleScheduleChange('theory', idx, 'end_time', e.target.value)} />
                      </div>
                      <button type="button" onClick={() => removeScheduleRow('theory', idx)} style={{ background: 'none', border: 'none', color: '#f43f5e', cursor: 'pointer', paddingBottom: '0.5rem' }} title="Remove Class">
                        <svg style={{width:'1.5rem', height:'1.5rem'}} fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"></path></svg>
                      </button>
                    </div>
                  ))}
                  <button type="button" onClick={() => addScheduleRow('theory')} style={{ background: 'rgba(59, 130, 246, 0.1)', color: '#60a5fa', border: '1px dashed rgba(59, 130, 246, 0.4)', padding: '0.75rem', borderRadius: '0.5rem', width: '100%', cursor: 'pointer', fontWeight: 600, marginTop: '0.5rem' }}>
                    + Add Theory Class
                  </button>
                </div>

                {courseForm.type === 'combined' && (
                  <div className={styles.workloadContainer} style={{ marginTop: '1.5rem', background: 'linear-gradient(135deg, rgba(30, 41, 59, 0.5), rgba(88, 28, 135, 0.2))' }}>
                    <h3 className={styles.workloadTitle} style={{ borderColor: 'rgba(168, 85, 247, 0.3)' }}>
                      <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19.428 15.428a2 2 0 00-1.022-.547l-2.387-.477a6 6 0 00-3.86.517l-.318.158a6 6 0 01-3.86.517L6.05 15.21a2 2 0 00-1.806.547M8 4h8l-1 1v5.172a2 2 0 00.586 1.414l5 5c1.26 1.26.367 3.414-1.415 3.414H4.828c-1.782 0-2.674-2.154-1.414-3.414l5-5A2 2 0 009 10.172V5L8 4z"></path></svg>
                      Lab Timetable Configuration
                    </h3>
                    {(courseForm.lab_schedule || []).map((schedule, idx) => (
                      <div key={`lab-${idx}`} style={{ display: 'flex', gap: '1rem', marginBottom: '1rem', alignItems: 'flex-end' }}>
                        <div className={styles.inputGroup} style={{ flex: 1 }}>
                          <label className={`${styles.label} ${styles.labelPurple}`}>Lab {idx + 1} Day</label>
                          <select className={`${styles.input} ${styles.inputPurple}`} value={schedule.day_of_week} onChange={e => handleScheduleChange('lab', idx, 'day_of_week', e.target.value)}>
                            <option value="Monday">Monday</option>
                            <option value="Tuesday">Tuesday</option>
                            <option value="Wednesday">Wednesday</option>
                            <option value="Thursday">Thursday</option>
                            <option value="Friday">Friday</option>
                            <option value="Saturday">Saturday</option>
                            <option value="Sunday">Sunday</option>
                          </select>
                        </div>
                        <div className={styles.inputGroup} style={{ flex: 1 }}>
                          <label className={`${styles.label} ${styles.labelPurple}`}>Start Time</label>
                          <input type="time" required className={`${styles.input} ${styles.inputPurple}`} value={schedule.start_time} onChange={e => handleScheduleChange('lab', idx, 'start_time', e.target.value)} />
                        </div>
                        <div className={styles.inputGroup} style={{ flex: 1 }}>
                          <label className={`${styles.label} ${styles.labelPurple}`}>End Time</label>
                          <input type="time" required className={`${styles.input} ${styles.inputPurple}`} value={schedule.end_time} onChange={e => handleScheduleChange('lab', idx, 'end_time', e.target.value)} />
                        </div>
                        <button type="button" onClick={() => removeScheduleRow('lab', idx)} style={{ background: 'none', border: 'none', color: '#f43f5e', cursor: 'pointer', paddingBottom: '0.5rem' }} title="Remove Class">
                          <svg style={{width:'1.5rem', height:'1.5rem'}} fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"></path></svg>
                        </button>
                      </div>
                    ))}
                    <button type="button" onClick={() => addScheduleRow('lab')} style={{ background: 'rgba(168, 85, 247, 0.1)', color: '#c084fc', border: '1px dashed rgba(168, 85, 247, 0.4)', padding: '0.75rem', borderRadius: '0.5rem', width: '100%', cursor: 'pointer', fontWeight: 600, marginTop: '0.5rem' }}>
                      + Add Lab Class
                    </button>
                  </div>
                )}
              </div>

              <button type="submit" className={styles.submitBtn}>
                {editingCourseId ? 'Save Course Updates' : 'Generate Complete 16-Week Course'}
              </button>
            </form>
          </div>
        )}

        <div className={styles.courseGrid}>
          {courses.map(course => (
            <div key={course.id} onClick={() => setActiveCourse(course)} className={styles.courseCard}>
              <div className={styles.cardHeader}>
                <div className={styles.cardIcon}>
                  {course.course_code.split('-')[0] || 'CS'}
                </div>
                <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
                  <span className={styles.badgeType}>{course.type}</span>
                  <button onClick={(e) => { 
                    e.stopPropagation();
                    setEditingCourseId(course.id);
                    setCourseForm({
                      ...course,
                      semester_name: course.semester_name ?? '',
                      instructor: course.instructor ?? '',
                      start_date: (course.start_date ?? '').split('T')[0],
                    });
                    setShowAddCourse(true);
                  }} style={{ background: 'none', border: 'none', color: '#60a5fa', cursor: 'pointer', padding: 0 }} title="Edit Course">
                    <svg style={{width:'1.25rem', height:'1.25rem'}} fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"></path></svg>
                  </button>
                  <button onClick={(e) => handleDeleteCourse(course.id, e)} style={{ background: 'none', border: 'none', color: '#f43f5e', cursor: 'pointer', padding: 0 }} title="Delete Course">
                    <svg style={{width:'1.25rem', height:'1.25rem'}} fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"></path></svg>
                  </button>
                </div>
              </div>
              <h3 className={styles.courseTitle}>{course.name}</h3>
              <div className={styles.courseCode} style={{ marginBottom: '0.5rem' }}>{course.course_code} • {course.instructor}</div>
              <div style={{ fontSize: '0.75rem', color: '#cbd5e1', marginBottom: '1rem' }}>
                Gender: <strong style={{color: 'white', textTransform: 'capitalize'}}>{course.gender_allocation}</strong> | Duration: <strong style={{color: 'white'}}>{course.semester_weeks} Weeks</strong>
              </div>
              
              <div className={styles.cardStats}>
                <div className={styles.statItem}>
                  <span className={styles.statValue}>{course.theory_weekly_hours + course.lab_weekly_hours}</span>
                  <span className={styles.statLabel}>Hrs/Week</span>
                </div>
                <div className={styles.statItem}>
                  <span className={styles.statValue}>{course.semester_weeks}</span>
                  <span className={styles.statLabel}>Weeks</span>
                </div>
              </div>
            </div>
          ))}
          {courses.length === 0 && !showAddCourse && (
            <div className={styles.emptyState}>
              <svg className={styles.emptyIcon} fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.5" d="M12 6v6m0 0v6m0-6h6m-6 0H6"></path></svg>
              <h3 className={styles.emptyTitle}>No Courses Found</h3>
              <p className={styles.emptyDesc}>Click &ldquo;Add New Course&rdquo; to generate your first 16-week attendance schedule.</p>
            </div>
          )}
        </div>
      </div>
    );
  }

  // --- INSIDE COURSE VIEW ---
  return (
    <div className={styles.dashboardContainer}>
      {!selectedSessionId && (
        <div className={styles.courseDetailHeader}>
          <div className={styles.courseDetailGlow}></div>
          
          <div className={styles.courseDetailTop}>
            <button title="Close Course" onClick={() => {setActiveCourse(null); setSelectedSessionId(null);}} className={styles.closeBtn}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path strokeLinecap="round" strokeLinejoin="round" d="M19 12H5M12 19l-7-7 7-7"/></svg>
            </button>
            <div>
              <div style={{display: 'flex', alignItems: 'center', gap: '0.75rem'}}>
                <span className={styles.badgeType}>{activeCourse.type}</span>
                <span className={styles.courseCode} style={{marginBottom: 0, width: 'auto'}}>{activeCourse.course_code}</span>
              </div>
              <h1 className={styles.courseDetailTitle}>{activeCourse.name}</h1>
              <p className={styles.courseInstructor}>
                <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"></path></svg>
                Instructor: {activeCourse.instructor}
              </p>
            </div>
          </div>

          <div className={styles.tabContainer}>
            <button onClick={() => setCourseTab('students')} className={`${styles.tabBtn} ${courseTab === 'students' ? styles.tabBtnActive : ''}`}>1. Roster Management</button>
            <button onClick={() => setCourseTab('attendance')} className={`${styles.tabBtn} ${courseTab === 'attendance' ? styles.tabBtnActive : ''}`}>2. Attendance</button>
            <button onClick={() => setCourseTab('tracking')} className={`${styles.tabBtn} ${courseTab === 'tracking' ? styles.tabBtnActive : ''}`}>3. Real-Time Tracking</button>
          </div>
        </div>
      )}

      {courseTab === 'students' && (
        <div className={styles.splitLayout}>
          <div className={styles.card}>
            <h2 className={styles.cardTitle}>
              <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M18 9v3m0 0v3m0-3h3m-3 0h-3m-2-5a4 4 0 11-8 0 4 4 0 018 0zM3 20a6 6 0 0112 0v1H3v-1z"></path></svg>
              Add Student to Roster
            </h2>
            <form onSubmit={handleEnrollStudent}>
              <div className={styles.inputGroup} style={{marginBottom: '1rem'}}>
                <label className={styles.label}>Student Name</label>
                <input required placeholder="e.g. Alice Smith" title="Student Name" className={styles.input} value={studentForm.name} onChange={e => setStudentForm({...studentForm, name: e.target.value})} />
              </div>
              <div className={styles.inputGroup} style={{marginBottom: '1.5rem'}}>
                <label className={styles.label}>Roll Number</label>
                <input required placeholder="e.g. FA26-BSE-001" title="Roll Number" className={styles.input} value={studentForm.roll_no} onChange={e => setStudentForm({...studentForm, roll_no: e.target.value})} />
              </div>
              {activeCourse?.type === 'combined' && (
                <div className={styles.inputGroup} style={{marginBottom: '1.5rem'}}>
                  <label className={styles.label}>Section Type</label>
                  <select title="Section Type" className={styles.select} value={studentForm.enrollment_type} onChange={e => setStudentForm({...studentForm, enrollment_type: e.target.value})}>
                    <option value="both">Theory & Lab</option>
                    <option value="theory">Theory Only</option>
                    <option value="lab">Lab Only</option>
                  </select>
                </div>
              )}
              <button type="submit" className={styles.submitBtn}>Enroll Student & Generate Register</button>
            </form>
          </div>
          <div className={styles.card}>
            <h2 className={styles.cardTitle}>
              <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z"></path></svg>
              Enrolled Students
              <span className={styles.cardTitleCount}>{enrolledStudents.length} Total</span>
            </h2>
            <div className={styles.listScroll}>
              {enrolledStudents.map(s => (
                <div key={s.id} className={styles.rosterItem}>
                  <div style={{display: 'flex', alignItems: 'center'}}>
                    <div className={styles.rosterAvatar}>{s.name.charAt(0)}</div>
                    <div className={styles.rosterInfo}>
                      <span className={styles.rosterName}>{s.name}</span>
                      <span className={styles.rosterRoll}>
                        {s.student_roll_no}
                        {activeCourse?.type === 'combined' && (
                          <span className={styles.enrollmentBadge}>
                            {s.enrollment_type || 'both'}
                          </span>
                        )}
                      </span>
                    </div>
                    <button 
                      className={styles.deleteStudentBtn} 
                      onClick={() => handleDeleteEnrollment(s.id)}
                      title="Remove Student"
                    >
                      <svg fill="none" stroke="currentColor" viewBox="0 0 24 24" width="16" height="16">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                      </svg>
                    </button>
                  </div>
                </div>
              ))}
              {enrolledStudents.length === 0 && (
                <div className={styles.emptyList}>
                  <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 6v6m0 0v6m0-6h6m-6 0H6"></path></svg>
                  <p className={styles.headerSubtitle}>No students enrolled yet. Add one from the left.</p>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {courseTab === 'attendance' && (
        <>
          {!selectedSessionId ? (
            <div className={styles.splitLayout}>
              <div className={styles.card}>
                <h2 className={styles.cardTitle}>
                  <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"></path></svg>
                  16-Week Schedule
                </h2>
                <div className={styles.scheduleMeta}>
                  <span>{courseSessions.length || 0} Classes</span>
                </div>
                <div className={styles.listScroll}>
                  {(() => {
                    const groupedSessions: { [key: number]: SessionRecord[] } = {};
                    if (activeCourse && activeCourse.start_date) {
                      const startDate = new Date(activeCourse.start_date);
                      const startDay = startDate.getDay();
                      const diff = startDate.getDate() - startDay + (startDay === 0 ? -6 : 1); // Monday
                      const weekStart = new Date(startDate);
                      weekStart.setDate(diff);
                      weekStart.setHours(0,0,0,0);
                      
                      courseSessions.forEach(session => {
                        const sessionDate = new Date(session.date);
                        sessionDate.setHours(0,0,0,0);
                        const diffTime = sessionDate.getTime() - weekStart.getTime();
                        const diffDays = Math.floor(diffTime / (1000 * 60 * 60 * 24));
                        const weekNum = Math.floor(diffDays / 7) + 1;
                        
                        if (!groupedSessions[weekNum]) {
                          groupedSessions[weekNum] = [];
                        }
                        groupedSessions[weekNum].push(session);
                      });
                    }
                    
                    return Object.keys(groupedSessions).sort((a,b) => parseInt(a) - parseInt(b)).map(weekNum => (
                      <div key={`week-${weekNum}`} style={{ marginBottom: '1.25rem' }}>
                        <div style={{ fontSize: '0.75rem', fontWeight: 600, color: '#94a3b8', marginBottom: '0.5rem', textTransform: 'uppercase', letterSpacing: '0.05em', borderBottom: '1px solid rgba(255,255,255,0.1)', paddingBottom: '0.25rem' }}>
                          Week {weekNum}
                        </div>
                        {groupedSessions[parseInt(weekNum)].sort((a, b) => new Date(a.date).getTime() - new Date(b.date).getTime()).map(s => (
                          <div key={s.id} onClick={() => fetchSessionAttendance(s.id)} className={`${styles.sessionItem} ${selectedSessionId === s.id ? styles.sessionItemActive : ''}`}>
                            <div className={styles.sessionTop}>
                              <span className={styles.sessionDate}>
                                <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"></path></svg>
                                {new Date(s.date).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })}
                              </span>
                              <span className={`${styles.sessionType} ${s.session_type === 'lab' ? styles.sessionTypeLab : ''}`}>{s.session_type}</span>
                            </div>
                            <div className={styles.sessionBottom}>
                              <span className={styles.sessionTime}>{s.start_time.substring(0,5)} - {s.end_time.substring(0,5)}</span>
                              <span className={`${styles.sessionStatus} ${s.status === 'pending' ? styles.statusPending : styles.statusCompleted}`}>{s.status}</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    ));
                  })()}
                </div>
              </div>
              <div className={styles.card}>
                <h2 className={styles.cardTitle}>
                  <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4"></path></svg>
                  <span>Attendance</span>
                </h2>
                <div className={styles.emptyList} style={{padding: '5rem 0'}}>
                  <svg fill="none" stroke="currentColor" viewBox="0 0 24 24" style={{width: '4rem', height: '4rem'}}><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.5" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"></path></svg>
                  <h3 className={styles.headerTitle} style={{fontSize: '1.5rem'}}>Select a Class Session</h3>
                  <p className={styles.headerSubtitle}>Choose a day from the 16-week schedule on the left to view the roster and mark attendance.</p>
                </div>
              </div>
            </div>
          ) : (
            <div className={styles.focusViewContainer}>
              {(() => {
                const activeSession = courseSessions.find(s => s.id === selectedSessionId);
                const isCompleted = activeSession?.status === 'completed';
                
                return (
                  <div style={{ maxWidth: '800px', margin: '0 auto', width: '100%' }}>
                    <div className={styles.focusHeader}>
                      <div>
                        <button className={styles.backBtn} onClick={() => setSelectedSessionId(null)}>
                          <svg fill="none" stroke="currentColor" viewBox="0 0 24 24" style={{width: '1.25rem', height: '1.25rem'}}><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M10 19l-7-7m0 0l7-7m-7 7h18"></path></svg>
                          Back to Schedule
                        </button>
                        <h2 className={styles.focusTitle} style={{marginTop: '1.5rem'}}>
                          {activeSession ? `${new Date(activeSession.date).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })} • ${activeSession.start_time.substring(0,5)}` : 'Session Details'}
                        </h2>
                        <p className={styles.focusSubtitle}>
                          {activeCourse.course_code} • {activeCourse.name} • {activeSession?.session_type?.toUpperCase()}
                        </p>
                      </div>
                      <div>
                        <span className={`${styles.statusBadge} ${isCompleted ? styles.badgeGreen : styles.badgeYellow}`} style={{fontSize: '1rem', padding: '0.75rem 1.5rem'}}>
                          {isCompleted ? 'Marked Completed' : 'Pending Attendance'}
                        </span>
                      </div>
                    </div>
                    
                    <div className={styles.card} style={{padding: '0'}}>
                      <div className={styles.listScroll} style={{maxHeight: '60vh', padding: '1.5rem'}}>
                        {attendanceRecords.length === 0 && (
                          <div className={styles.emptyList}>
                            <p style={{color: '#fbbf24', background: 'rgba(245, 158, 11, 0.1)', padding: '1rem', borderRadius: '0.75rem', border: '1px solid rgba(245, 158, 11, 0.2)'}}>No students were enrolled when this session was generated. Enroll students first.</p>
                          </div>
                        )}
                        {attendanceRecords.map(record => {
                          let studentStats = trackingData.find(t => t.student.id === record.student.id)?.summary;
                          if (activeCourse?.type === 'combined' && activeSession) {
                            const targetCode = activeCourse.course_code + (activeSession.session_type === 'theory' ? '-T' : '-L');
                            studentStats = trackingData.find(t => t.student.id === record.student.id && t.summary.course_code === targetCode)?.summary;
                          }
                          
                          return (
                            <div key={record.id} className={`${styles.attendanceRow} ${record.status === 'present' ? styles.attendanceRowPresent : record.status === 'absent' ? styles.attendanceRowAbsent : ''} ${isCompleted ? styles.attendanceLocked : ''}`}>
                              <div style={{display: 'flex', alignItems: 'center'}}>
                                <div className={styles.rosterAvatar} style={{background: 'rgba(0,0,0,0.5)', border: '1px solid rgba(255,255,255,0.1)'}}>
                                  {record.student.name.charAt(0)}
                                </div>
                                <div className={styles.rosterInfo}>
                                  <div className={styles.rosterName}>{record.student.name}</div>
                                  <div className={styles.rosterRoll}>
                                    {record.student.student_roll_no}
                                    {activeCourse?.type === 'combined' && activeSession && (
                                      <span style={{marginLeft: '8px', color: 'var(--accent)', fontSize: '0.65rem', textTransform: 'uppercase', background: 'rgba(255,255,255,0.1)', padding: '2px 6px', borderRadius: '4px'}}>
                                        {activeSession.session_type}
                                      </span>
                                    )}
                                  </div>
                                </div>
                              </div>
                              
                              {studentStats && (
                                <div style={{marginLeft: 'auto', marginRight: '2rem', display: 'flex', gap: '1.5rem', fontSize: '0.875rem', fontWeight: 600}}>
                                  <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
                                    <span style={{color: '#94a3b8', fontSize: '0.7rem', textTransform: 'uppercase', letterSpacing: '0.05em'}}>Present</span>
                                    <span style={{color: '#34d399'}}>{studentStats.attended}</span>
                                  </div>
                                  <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
                                    <span style={{color: '#94a3b8', fontSize: '0.7rem', textTransform: 'uppercase', letterSpacing: '0.05em'}}>Absent</span>
                                    <span style={{color: '#fb7185'}}>{studentStats.total_conducted > 0 ? (studentStats.total_conducted - studentStats.attended) : 0}</span>
                                  </div>
                                </div>
                              )}
                              
                              <div className={styles.actionBtns}>
                                <button onClick={() => !isCompleted && markAttendance(record.id, 'present')} className={`${styles.markBtn} ${record.status === 'present' ? styles.markBtnPresentActive : ''}`}>Present</button>
                                <button onClick={() => !isCompleted && markAttendance(record.id, 'absent')} className={`${styles.markBtn} ${record.status === 'absent' ? styles.markBtnAbsentActive : ''}`}>Absent</button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                    
                    {attendanceRecords.length > 0 && (
                      <div style={{ marginTop: '1rem' }}>
                        {isCompleted ? (
                          <button onClick={editAttendanceSession} className={styles.editAttendanceBtn}>
                            Edit Attendance
                          </button>
                        ) : (
                          <button onClick={submitAttendanceSession} className={styles.submitAttendanceBtn}>
                            Submit & Lock Attendance
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                );
              })()}
            </div>
          )}
        </>
      )}

      {courseTab === 'tracking' && (
        <div className={styles.card} style={{padding: 0}}>
          <div className={styles.trackingHeader} style={{padding: '2rem'}}>
            <div>
              <h2 className={styles.trackingTitle}>
                <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"></path></svg>
                Real-Time Eligibility Tracking
              </h2>
              <p className={styles.trackingSubtitle}>Strictly enforces 75% threshold based on completed classes.</p>
              
              <div style={{ marginTop: '1.5rem', position: 'relative', maxWidth: '400px' }}>
                <input 
                  type="text" 
                  title="Search Tracking"
                  placeholder="Search student by name or roll no..." 
                  value={trackingSearch}
                  onChange={(e) => setTrackingSearch(e.target.value)}
                  className={styles.input}
                />
                <svg fill="none" stroke="currentColor" viewBox="0 0 24 24" style={{position: 'absolute', right: '1rem', top: '0.875rem', width: '1.25rem', height: '1.25rem', color: '#94a3b8'}}><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"></path></svg>
              </div>

              {activeCourse?.type === 'combined' && (
                <div style={{ display: 'flex', gap: '1rem', marginTop: '1.5rem' }}>
                  <button 
                    onClick={() => setTrackingTab('theory')}
                    className={`${styles.tabBtn} ${trackingTab === 'theory' ? styles.tabBtnActive : ''}`}
                  >
                    Theory Section
                  </button>
                  <button 
                    onClick={() => setTrackingTab('lab')}
                    className={`${styles.tabBtn} ${trackingTab === 'lab' ? styles.tabBtnActive : ''}`}
                  >
                    Lab Section
                  </button>
                </div>
              )}
            </div>
            <div className={styles.legend}>
              <span className={styles.legendItem}><div className={`${styles.legendDot} ${styles.bgGreen}`}></div> Eligible</span>
              <span className={styles.legendItem}><div className={`${styles.legendDot} ${styles.bgYellow}`}></div> Warning</span>
              <span className={styles.legendItem}><div className={`${styles.legendDot} ${styles.bgRed}`}></div> Short</span>
            </div>
          </div>
          {(() => {
            const renderTable = (data: typeof trackingData, title?: string) => (
              <div style={{ marginBottom: title ? '2rem' : '0' }}>
                {title && (
                  <h3 style={{ padding: '0 2rem 1rem', fontSize: '1.1rem', fontWeight: 'bold', color: 'white', borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                    {title}
                  </h3>
                )}
                <div className={styles.tableWrapper}>
                  <table className={styles.table}>
                    <thead>
                      <tr>
                        <th>Student</th>
                        <th className={styles.center}>Conducted</th>
                        <th className={styles.center}>Attended</th>
                        <th className={styles.center}>Absent</th>
                        <th className={styles.center}>Percentage</th>
                        <th className={styles.right}>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.length === 0 && (
                        <tr><td colSpan={6} className={styles.center} style={{padding: '4rem 0'}}>
                          <div className={styles.emptyList}>
                            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.5" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
                            <p className={styles.headerSubtitle}>No tracking data available. Ensure students are enrolled and attendance is marked.</p>
                          </div>
                        </td></tr>
                      )}
                      {data.map((row, idx) => {
                        const perc = row.summary.percentage;
                        const colorClass = perc >= 75 ? styles.colorGreen : perc >= 65 ? styles.colorYellow : styles.colorRed;
                        const bgClass = perc >= 75 ? styles.bgGreen : perc >= 65 ? styles.bgYellow : styles.bgRed;
                        const badgeClass = perc >= 75 ? styles.badgeGreen : perc >= 65 ? styles.badgeYellow : styles.badgeRed;
                        
                        return (
                          <tr key={idx}>
                            <td>
                              <div className={styles.tdName}>{row.student.name}</div>
                              <div className={styles.tdRoll}>{row.student.student_roll_no}</div>
                            </td>
                            <td className={`${styles.center} ${styles.tdNumber}`}>{row.summary.total_conducted}</td>
                            <td className={`${styles.center} ${styles.tdNumber}`}>{row.summary.attended}</td>
                            <td className={`${styles.center} ${styles.tdNumber}`} style={{ color: row.summary.absent > 0 ? '#fb7185' : 'inherit' }}>{row.summary.absent}</td>
                            <td className={styles.center}>
                              <div className={styles.percentageContainer}>
                                <span className={`${styles.percentageText} ${colorClass}`}>
                                  {perc.toFixed(1)}%
                                </span>
                                <div className={styles.percentageBarBg}>
                                  <div className={`${styles.percentageBarFill} ${bgClass}`} style={{ width: `${Math.min(100, Math.max(0, perc))}%` }}></div>
                                </div>
                              </div>
                            </td>
                            <td className={styles.right}>
                              <span className={`${styles.statusBadge} ${badgeClass}`}>
                                {row.summary.eligibility}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            );

            const filteredData = trackingData.filter(t => 
              t.student.name.toLowerCase().includes(trackingSearch.toLowerCase()) || 
              (t.student.student_roll_no && t.student.student_roll_no.toLowerCase().includes(trackingSearch.toLowerCase()))
            );

            if (activeCourse?.type === 'combined') {
              const theoryData = filteredData.filter(t => t.summary.course_code.endsWith('-T'));
              const labData = filteredData.filter(t => t.summary.course_code.endsWith('-L'));
              return trackingTab === 'theory' 
                ? renderTable(theoryData) 
                : renderTable(labData);
            } else {
              return renderTable(filteredData);
            }
          })()}
        </div>
      )}
    </div>
  );
}
