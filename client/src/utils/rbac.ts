import {
  IconDashboard,
  IconStaffs,
  IconStudents,
  IconClasses,
  IconBatches,
  IconTests,
  IconBoardMarks,
  IconQuestions,
  IconQuestionPaperGenerator,
  IconReports,
  IconAttendance,
  IconFee,
  IconTimetable,
  IconLiveClass,
  IconSms,
  IconNoticeboard,
  IconParentConnect,
  IconCounsellings,
  IconHostel,
  IconBlueprint,
  IconGatePass,
  IconAdmission,
  IconLeaderboard,
  IconSettings,
  IconReportCard,
  IconExamManagement,
  IconCalendar,
  IconDiscipline,
  IconIssues,
  IconNotifications,
  IconProfile
} from '../components/ModuleIcons';
import { UserRole } from '../context/AuthContext';

export interface NavItemConfig {
  id: string;
  label: string;
  icon: any;
  targetTab: string;
  description?: string;
  isOtherTool?: boolean;
}

// Tabs whose screens are connected to the Django API. Add a tab here when its screen is wired up.
export const LIVE_TABS = new Set<string>(['dashboard-home', 'staffs', 'students', 'classes', 'batches', 'admission', 'attendance', 'timetable', 'timetable-generator', 'leaderboard', 'report-card', 'board-marks', 'questions', 'qpaper', 'tests', 'reports',
  // Chandrakala's exam and campus modules
  'exam-management', 'my-exam-duty', 'invigilator-requests', 'invigilation-scan', 'exam-seating', 'hostel', 'gate-pass', 'blueprint', 'sms', 'noticeboard', 'fee', 'college-calendar', 'floor-issues', 'test-results', 'my-profile']);

// Modules shown in the workspace, sidebar and Ctrl K search. The Dashboard entry stays so the
// sidebar can always return home.
export const SHOWN_TABS = new Set<string>([
  'dashboard-home',
  'my-profile',
  'staffs',
  'students',
  'classes',
  'batches',
  'admission',
  'attendance',
  'timetable',
  'timetable-generator',
  'tests',
  'board-marks',
  'questions',
  'qpaper',
  'reports',
  'report-card',
  'leaderboard',
  'live-class',
  'exam-management',
  'my-exam-duty',
  'invigilator-requests',
  'invigilation-scan',
  'exam-seating',
  'hostel',
  'gate-pass',
  'test-results',
  'blueprint',
  'sms',
  'noticeboard',
  'fee',
  'college-calendar',
  'floor-issues'
]);

// Student and parent screens of these modules are not connected yet (parents are not linked to their
// children, and students have no outpass or hostel screen of their own on the server).
const HIDDEN_FOR: Record<string, string[]> = { STUDENT: ['gate-pass', 'hostel'], PARENT: ['fee', 'exam-seating'] };

// Every role's tiles are shown. Tiles whose screen is not wired to the API yet open the
// "coming soon" card (see App.tsx), so the workspace is never empty.
export function getRoleNavigation(role: UserRole | string | undefined): ReturnType<typeof allRoleNavigation> {
  const nav = allRoleNavigation(role);
  return {
    ...nav,
    menuItems: nav.menuItems.filter((i) => SHOWN_TABS.has(i.targetTab) && !(HIDDEN_FOR[String(role)] || []).includes(i.targetTab)),
    otherTools: nav.otherTools.filter((i) => SHOWN_TABS.has(i.targetTab))
  };
}

function allRoleNavigation(role: UserRole | string | undefined): {
  menuItems: NavItemConfig[];
  otherTools: NavItemConfig[];
  roleTitle: string;
  roleSubtitle: string;
} {
  switch (role) {
    case 'TEACHER':
      return {
        roleTitle: 'Faculty Lecturer Workspace',
        roleSubtitle: 'Manage your assigned classes, daily lectures, timetable, attendance and student marks.',
        menuItems: [
          { id: 'dashboard', label: 'My Dashboard', icon: IconDashboard, targetTab: 'dashboard-home', description: 'Faculty daily overview & tasks' },
          { id: 'my-profile', label: 'My Profile', icon: IconProfile, targetTab: 'my-profile', description: 'Your details, sign-in ID and photo' },
          { id: 'timetable', label: 'My Timetable & Schedule', icon: IconTimetable, targetTab: 'timetable', description: 'Weekly lecture timetable & proxy duties' },
          { id: 'students', label: 'My Class Students', icon: IconStudents, targetTab: 'students', description: 'Roster of enrolled students in your batches' },
          { id: 'tests', label: 'Tests & Assessments', icon: IconTests, targetTab: 'tests', description: 'Unit tests & internal assessments' },
          { id: 'qpaper', label: 'Question Paper Generator', icon: IconQuestionPaperGenerator, targetTab: 'qpaper', description: 'NEET, JEE and custom papers from the question banks' },
          { id: 'board-marks', label: 'Board Marks', icon: IconBoardMarks, targetTab: 'board-marks', description: 'PU board examination scores' },
          { id: 'live-class', label: 'Class Recordings', icon: IconLiveClass, targetTab: 'live-class', description: 'Upload lecture streams for absent students' },
          { id: 'my-exam-duty', label: 'My Exam Duties', icon: IconNotifications, targetTab: 'my-exam-duty', description: 'Duties assigned to you with exam details' },
          { id: 'counsellings', label: 'Counselling', icon: IconCounsellings, targetTab: 'counsellings', description: 'Log & track student counselling sessions' },
          { id: 'college-calendar', label: 'College Calendar', icon: IconCalendar, targetTab: 'college-calendar', description: 'Holidays, exams & institutional events' },
          { id: 'noticeboard', label: 'Announcements & Noticeboard', icon: IconNoticeboard, targetTab: 'noticeboard', description: 'Campus circulars & academic notices' },
          { id: 'settings', label: 'Notifications', icon: IconNotifications, targetTab: 'settings', description: 'Your alerts & device notification settings' }
        ],
        otherTools: [
          { id: 'report-card', label: 'Report Card Remarks', icon: IconReportCard, targetTab: 'report-card', description: 'Enter subject teacher remarks & grades', isOtherTool: true }
        ]
      };

    case 'HOD':
      return {
        roleTitle: 'Department Head (HOD) Portal',
        roleSubtitle: 'Department academic governance, faculty timetable matrix, substitute allocations and performance.',
        menuItems: [
          { id: 'dashboard', label: 'HOD Dashboard', icon: IconDashboard, targetTab: 'dashboard-home', description: 'Department academic KPIs' },
          { id: 'my-profile', label: 'My Profile', icon: IconProfile, targetTab: 'my-profile', description: 'Your details, sign-in ID and photo' },
          { id: 'staffs', label: 'Department Staff', icon: IconStaffs, targetTab: 'staffs', description: 'Faculty and staff of your department only' },
          { id: 'timetable', label: 'Department Timetable', icon: IconTimetable, targetTab: 'timetable', description: 'Substitution center & lecture matrix' },
          { id: 'students', label: 'Department Students', icon: IconStudents, targetTab: 'students', description: 'All PUC students in department' },
          { id: 'tests', label: 'Department Tests', icon: IconTests, targetTab: 'tests', description: 'Test schedules & question banks' },
          { id: 'qpaper', label: 'Question Paper Generator', icon: IconQuestionPaperGenerator, targetTab: 'qpaper', description: 'NEET, JEE and custom papers from the question banks' },
          { id: 'my-exam-duty', label: 'Exam Notifications', icon: IconNotifications, targetTab: 'my-exam-duty', description: 'Exam requests and the duties you were assigned' },
          { id: 'invigilator-requests', label: 'Duty Requests', icon: IconExamManagement, targetTab: 'invigilator-requests', description: 'Pick free faculty when Exam Management asks' },
          { id: 'college-calendar', label: 'College Calendar', icon: IconCalendar, targetTab: 'college-calendar', description: 'Holidays, exams & institutional events' },
          { id: 'noticeboard', label: 'Noticeboard', icon: IconNoticeboard, targetTab: 'noticeboard', description: 'Institutional circulars' },
          { id: 'settings', label: 'Notifications', icon: IconNotifications, targetTab: 'settings', description: 'Your alerts & device notification settings' }
        ],
        otherTools: [
          { id: 'report-card', label: 'Report Card Review', icon: IconReportCard, targetTab: 'report-card', description: 'HOD remarks & verification', isOtherTool: true }
        ]
      };

    case 'STUDENT':
      return {
        roleTitle: 'Student Academic Portal',
        roleSubtitle: 'Access your daily class timetable, attendance records, test marks, report cards and outpass status.',
        menuItems: [
          { id: 'dashboard', label: 'My Overview', icon: IconDashboard, targetTab: 'dashboard-home', description: 'Attendance %, timetable & test alerts' },
          { id: 'my-profile', label: 'My Profile', icon: IconProfile, targetTab: 'my-profile', description: 'Your details, sign-in ID and photo' },
          { id: 'timetable', label: 'Class Timetable', icon: IconTimetable, targetTab: 'timetable', description: 'Daily lectures, periods & classrooms' },
          { id: 'attendance', label: 'My Attendance', icon: IconAttendance, targetTab: 'attendance', description: 'Lecture-wise presence & percentage' },
          { id: 'live-class', label: 'Missed Class Videos', icon: IconLiveClass, targetTab: 'live-class', description: 'Catch up on recorded lectures' },
          { id: 'tests', label: 'Tests & Marks', icon: IconTests, targetTab: 'tests', description: 'Scores in Unit Tests & NEET/JEE mocks' },
          { id: 'gate-pass', label: 'My Outpass Requests', icon: IconGatePass, targetTab: 'gate-pass', description: 'Apply for gate pass & view OTP status' },
          { id: 'exam-seating', label: 'Exam Seating', icon: IconExamManagement, targetTab: 'exam-seating', description: 'Room, floor and seat for upcoming exams' },
          { id: 'hostel', label: 'Hostel Info', icon: IconHostel, targetTab: 'hostel', description: 'Room, floor & mess details' },
          { id: 'fee', label: 'My Fee', icon: IconFee, targetTab: 'fee', description: 'Fee breakdown & receipts' },
          { id: 'noticeboard', label: 'Noticeboard', icon: IconNoticeboard, targetTab: 'noticeboard', description: 'Exam dates & college announcements' }
        ],
        otherTools: [
          { id: 'report-card', label: 'My Report Card', icon: IconReportCard, targetTab: 'report-card', description: 'Download term report cards & grades', isOtherTool: true }
        ]
      };

    case 'PARENT':
      return {
        roleTitle: 'Parent & Guardian Portal',
        roleSubtitle: 'Monitor your ward\'s academic progress, daily lecture attendance, report cards and approve outpass requests.',
        menuItems: [
          { id: 'dashboard', label: 'Ward Overview', icon: IconDashboard, targetTab: 'dashboard-home', description: 'Academic score, attendance & notices' },
          { id: 'my-profile', label: 'My Profile', icon: IconProfile, targetTab: 'my-profile', description: 'Your details, sign-in ID and photo' },
          { id: 'attendance', label: 'Daily Attendance', icon: IconAttendance, targetTab: 'attendance', description: 'Subject-wise class attendance log' },
          { id: 'test-results', label: 'Test Results', icon: IconTests, targetTab: 'test-results', description: "Your child's marks and rank in each test" },
          { id: 'gate-pass', label: 'Outpass', icon: IconGatePass, targetTab: 'gate-pass', description: 'Ask for your child\'s outpass and follow it' },
          { id: 'exam-seating', label: 'Exam Seating', icon: IconExamManagement, targetTab: 'exam-seating', description: "Your ward's room, floor and seat for upcoming exams" },
          { id: 'fee', label: 'Fee & Dues', icon: IconFee, targetTab: 'fee', description: 'Fee receipts & payment breakdown' },
          { id: 'noticeboard', label: 'College Notices', icon: IconNoticeboard, targetTab: 'noticeboard', description: 'Circulars from Principal office' }
        ],
        otherTools: [
          { id: 'report-card', label: 'Progress Report Card', icon: IconReportCard, targetTab: 'report-card', description: 'Institutional report cards & remarks', isOtherTool: true }
        ]
      };

    case 'FLOOR_ATTENDER':
      return {
        roleTitle: 'Floor Operations & Attendance Portal',
        roleSubtitle: 'Manage 1-Page Consolidated Classroom Lecture records, faculty time-in, photo verification & topics taught.',
        menuItems: [
          { id: 'dashboard', label: 'Floor Dashboard', icon: IconDashboard, targetTab: 'dashboard-home', description: 'Ongoing classes & floor room status' },
          { id: 'my-profile', label: 'My Profile', icon: IconProfile, targetTab: 'my-profile', description: 'Your details, sign-in ID and photo' },
          { id: 'attendance', label: 'Attendance', icon: IconAttendance, targetTab: 'attendance', description: 'Daily roll for students and teachers. Consolidated classroom log sheet (includes syllabus/topic taught)' },
          { id: 'invigilation-scan', label: 'Exam Invigilation Attendance', icon: IconExamManagement, targetTab: 'invigilation-scan', description: "Scan an invigilator's duty QR to verify attendance" },
          { id: 'timetable', label: 'Floor Timetable', icon: IconTimetable, targetTab: 'timetable', description: 'Room 201-204 scheduled lectures' },
          { id: 'floor-issues', label: 'Reporting Issues', icon: IconIssues, targetTab: 'floor-issues', description: 'Report maintenance/operational issues on your floor' },
          { id: 'noticeboard', label: 'Announcements & Duty Notices', icon: IconNoticeboard, targetTab: 'noticeboard', description: 'Daily floor assignments' },
          { id: 'settings', label: 'Notifications', icon: IconNotifications, targetTab: 'settings', description: 'Your alerts & device notification settings' }
        ],
        otherTools: []
      };

    case 'GATE_STAFF':
      return {
        roleTitle: 'Campus Gate Security & Outpass Portal',
        roleSubtitle: '6-factor verified student outpass control, pickup person photo verification, exit and return timestamps.',
        menuItems: [
          { id: 'dashboard', label: 'Security Dashboard', icon: IconDashboard, targetTab: 'dashboard-home', description: 'Active gate passes & campus alerts' },
          { id: 'my-profile', label: 'My Profile', icon: IconProfile, targetTab: 'my-profile', description: 'Your details, sign-in ID and photo' },
          { id: 'gate-pass', label: 'Gate Pass & Outpass', icon: IconGatePass, targetTab: 'gate-pass', description: 'Scan 4-digit code & record exit/entry' },
          { id: 'students', label: 'Student Identification', icon: IconStudents, targetTab: 'students', description: 'Quick search student ID & photos' },
          { id: 'noticeboard', label: 'Security Circulars', icon: IconNoticeboard, targetTab: 'noticeboard', description: 'Gate protocols & instructions' }
        ],
        otherTools: []
      };

    case 'WARDEN':
    case 'HEAD_WARDEN':
      return {
        roleTitle: 'Hostel & Residential Management Portal',
        roleSubtitle: 'Hostel blocks, night roll-call attendance, evening study monitoring and residential student outpass control.',
        menuItems: [
          { id: 'dashboard', label: 'Hostel Dashboard', icon: IconDashboard, targetTab: 'dashboard-home', description: 'Hostel occupancy & outpass count' },
          { id: 'my-profile', label: 'My Profile', icon: IconProfile, targetTab: 'my-profile', description: 'Your details, sign-in ID and photo' },
          { id: 'hostel', label: 'Hostel Management', icon: IconHostel, targetTab: 'hostel', description: 'Blocks, floors, rooms & beds' },
          { id: 'blueprint', label: 'Blueprint', icon: IconBlueprint, targetTab: 'blueprint', description: 'Hostel & classroom blueprint' },
          { id: 'attendance', label: 'Night Roll-Call & Study', icon: IconAttendance, targetTab: 'attendance', description: 'Night attendance & study tracking' },
          { id: 'gate-pass', label: 'Hostel Outpasses', icon: IconGatePass, targetTab: 'gate-pass', description: 'Review hosteller check-in/out' },
          { id: 'students', label: 'Hosteller Registry & Admission', icon: IconStudents, targetTab: 'students', description: 'Resident student profile & emergency contacts' },
          { id: 'discipline', label: 'Student Discipline', icon: IconDiscipline, targetTab: 'discipline', description: 'Log & track hosteller discipline incidents' },
          // Announcements are a Head Warden privilege only — a regular
          // Warden doesn't get to broadcast hostel-wide notices.
          ...(role === 'HEAD_WARDEN'
            ? [{ id: 'noticeboard', label: 'Announcements & Hostel Notices', icon: IconNoticeboard, targetTab: 'noticeboard', description: 'Mess schedule & hostel rules' }]
            : []),
          { id: 'settings', label: 'Notifications', icon: IconNotifications, targetTab: 'settings', description: 'Your alerts & device notification settings' }
        ],
        otherTools: []
      };

    case 'STAFF':
    case 'NON_TEACHING_STAFF':
      return {
        roleTitle: 'Administrative Staff Workspace',
        roleSubtitle: 'Campus operational records, office administration, staff directory and logistics.',
        menuItems: [
          { id: 'dashboard', label: 'Staff Dashboard', icon: IconDashboard, targetTab: 'dashboard-home', description: 'Daily operations & tasks' },
          { id: 'my-profile', label: 'My Profile', icon: IconProfile, targetTab: 'my-profile', description: 'Your details, sign-in ID and photo' },
          { id: 'staffs', label: 'Staff Directory', icon: IconStaffs, targetTab: 'staffs', description: 'Non-teaching personnel directory' },
          { id: 'students', label: 'Student Admissions', icon: IconStudents, targetTab: 'students', description: 'Student registry & records' },
          { id: 'fee', label: 'Accounts & Fee Desk', icon: IconFee, targetTab: 'fee', description: 'Fee records & receipts' },
          { id: 'noticeboard', label: 'Noticeboard', icon: IconNoticeboard, targetTab: 'noticeboard', description: 'Administrative announcements' }
        ],
        otherTools: [
          { id: 'report-card', label: 'Report Card Printing', icon: IconReportCard, targetTab: 'report-card', description: 'Bulk print report cards', isOtherTool: true }
        ]
      };

    case 'EXAM_DEPARTMENT':
      return {
        roleTitle: 'Exam Department Workspace',
        roleSubtitle: 'PU-level examination scheduling, seating and invigilation for Manchester PU College.',
        menuItems: [
          { id: 'dashboard', label: 'Dashboard', icon: IconDashboard, targetTab: 'dashboard-home' },
          { id: 'my-profile', label: 'My Profile', icon: IconProfile, targetTab: 'my-profile', description: 'Your details, sign-in ID and photo' },
          { id: 'exam-management', label: 'Exam Management', icon: IconExamManagement, targetTab: 'exam-management', description: 'Exams, rooms, seating & invigilation' },
          { id: 'invigilation-scan', label: 'Invigilation Scanner', icon: IconExamManagement, targetTab: 'invigilation-scan', description: "Scan an invigilator's QR to mark them present" },
          { id: 'college-calendar', label: 'College Calendar', icon: IconCalendar, targetTab: 'college-calendar', description: 'Exams appear here when they are set up' },
          { id: 'qpaper', label: 'Question Paper Generator', icon: IconQuestionPaperGenerator, targetTab: 'qpaper', description: 'NEET, JEE and custom papers from the question banks' },
          { id: 'noticeboard', label: 'Noticeboard', icon: IconNoticeboard, targetTab: 'noticeboard' },
          { id: 'settings', label: 'Settings', icon: IconSettings, targetTab: 'settings' }
        ],
        otherTools: []
      };

    case 'ADMIN':
    case 'PRINCIPAL':
    default:
      return {
        roleTitle: 'Institutional Management ERP',
        roleSubtitle: 'Complete executive administration of Manchester PU College - Manchester Campus.',
        menuItems: [
          { id: 'dashboard', label: 'Dashboard', icon: IconDashboard, targetTab: 'dashboard-home' },
          { id: 'my-profile', label: 'My Profile', icon: IconProfile, targetTab: 'my-profile', description: 'Your details, sign-in ID and photo' },
          { id: 'staffs', label: 'Staffs', icon: IconStaffs, targetTab: 'staffs' },
          { id: 'students', label: 'Students', icon: IconStudents, targetTab: 'students' },
          { id: 'classes', label: 'Classes', icon: IconClasses, targetTab: 'classes' },
          { id: 'batches', label: 'Batches', icon: IconBatches, targetTab: 'batches' },
          { id: 'tests', label: 'Tests', icon: IconTests, targetTab: 'tests' },
          { id: 'board-marks', label: 'Board Marks', icon: IconBoardMarks, targetTab: 'board-marks' },
          { id: 'qpaper', label: 'Question Paper Generator', icon: IconQuestionPaperGenerator, targetTab: 'qpaper' },
          { id: 'reports', label: 'Reports', icon: IconReports, targetTab: 'reports' },
          { id: 'attendance', label: 'Attendance', icon: IconAttendance, targetTab: 'attendance' },
          { id: 'timetable', label: 'Timetable', icon: IconTimetable, targetTab: 'timetable' },
          { id: 'timetable-generator', label: 'Timetable Generator', icon: IconTimetable, targetTab: 'timetable-generator' },
          { id: 'exam-management', label: 'Exam Management', icon: IconExamManagement, targetTab: 'exam-management' },
          { id: 'live-class', label: 'Live Class', icon: IconLiveClass, targetTab: 'live-class' },
          { id: 'fee', label: 'Fee', icon: IconFee, targetTab: 'fee', description: 'Fee setting and collection' },
          { id: 'sms', label: 'Sms', icon: IconSms, targetTab: 'sms' },
          { id: 'noticeboard', label: 'Noticeboard', icon: IconNoticeboard, targetTab: 'noticeboard' },
          { id: 'counsellings', label: 'Counsellings', icon: IconCounsellings, targetTab: 'counsellings' },
          { id: 'college-calendar', label: 'College Calendar', icon: IconCalendar, targetTab: 'college-calendar' },
          { id: 'discipline', label: 'Student Discipline', icon: IconDiscipline, targetTab: 'discipline' },
          { id: 'floor-issues', label: 'Reported Issues', icon: IconIssues, targetTab: 'floor-issues' },
          { id: 'hostel', label: 'Hostel', icon: IconHostel, targetTab: 'hostel' },
          { id: 'gate-pass', label: 'Gate Pass', icon: IconGatePass, targetTab: 'gate-pass' },
          { id: 'blueprint', label: 'Blueprint', icon: IconBlueprint, targetTab: 'blueprint' },
          { id: 'admission', label: 'Admission', icon: IconAdmission, targetTab: 'admission' },
          { id: 'leaderboard', label: 'Leaderboard', icon: IconLeaderboard, targetTab: 'leaderboard' },
          { id: 'report-card', label: 'Report Card', icon: IconReportCard, targetTab: 'report-card', description: 'Enter subject teacher remarks & grades' },
          { id: 'settings', label: 'Settings', icon: IconSettings, targetTab: 'settings' },
        ],
        otherTools: []
      };
  }
}

