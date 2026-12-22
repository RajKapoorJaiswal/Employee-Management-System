import { lazy, Suspense } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import {
  LayoutDashboard, Users, Shield, Building2, UsersRound, Clock, Megaphone, FolderOpen, BookOpen,
  IndianRupee, FolderKanban, Video, GitPullRequest, FileText, Settings, UserCircle, MessageSquare, Layers, Briefcase,
} from 'lucide-react';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import ProtectedRoute from './components/layout/ProtectedRoute';
import PortalShell from './components/layout/PortalShell';

const LoginPage = lazy(() => import('./pages/auth/LoginPage'));
const ForgotPasswordPage = lazy(() => import('./pages/auth/ForgotPasswordPage'));
const ResetPasswordPage = lazy(() => import('./pages/auth/ResetPasswordPage'));
const ForcePasswordChangePage = lazy(() => import('./pages/auth/ForcePasswordChangePage'));
const AdminDashboardPage = lazy(() => import('./pages/admin/AdminDashboardPage'));
const CategoriesPage = lazy(() => import('./pages/admin/CategoriesPage'));
const ManagersPermissionsPage = lazy(() => import('./pages/admin/ManagersPermissionsPage'));
const SalaryCompensationPage = lazy(() => import('./pages/admin/SalaryCompensationPage'));
const UnifiedPayrollPage = lazy(() => import('./pages/admin/UnifiedPayrollPage'));
const WorkforcePage = lazy(() => import('./pages/admin/WorkforcePage'));
const AnnouncementsPage = lazy(() => import('./pages/shared/AnnouncementsPage'));
const CompanyRulesPage = lazy(() => import('./pages/shared/CompanyRulesPage'));
const AuditReportsDemoPage = lazy(() => import('./pages/admin/AuditReportsDemoPage'));
const ManagerDashboardPage = lazy(() => import('./pages/manager/ManagerDashboardPage'));
const EmployeesPage = lazy(() => import('./pages/shared/EmployeesPage'));
const DocumentsPage = lazy(() => import('./pages/shared/DocumentsPage'));
const OrganizationPage = lazy(() => import('./pages/shared/OrganizationPage'));
const AttendancePage = lazy(() => import('./pages/shared/AttendancePage'));
const ProjectsTasksPage = lazy(() => import('./pages/shared/ProjectsTasksPage'));
const MeetingsPage = lazy(() => import('./pages/shared/MeetingsPage'));
const MessagesPage = lazy(() => import('./pages/shared/MessagesPage'));
const RequestsApprovalsPage = lazy(() => import('./pages/shared/RequestsApprovalsPage'));
const ProfilePage = lazy(() => import('./pages/shared/ProfilePage'));

function PageLoader() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center bg-slate-50 p-6">
      <div className="flex items-center gap-3 text-sm font-medium text-slate-600">
        <span className="h-5 w-5 animate-spin rounded-full border-2 border-slate-300 border-t-blue-600" />
        <span>Loading...</span>
      </div>
    </div>
  );
}

const ADMIN_NAV = [
  {
    section: 'Company Management',
    items: [
      { to: '/admin/dashboard', label: 'Dashboard', icon: LayoutDashboard },
      { to: '/admin/employees', label: 'Employees', icon: Users },
      { to: '/admin/documents', label: 'Employee Documents', icon: FolderOpen },
      { to: '/admin/departments', label: 'Departments', icon: Building2 },
      { to: '/admin/teams', label: 'Teams', icon: UsersRound },
      { to: '/admin/approvals', label: 'Approvals', icon: GitPullRequest },
      { to: '/admin/payroll', label: 'Payroll Overview', icon: IndianRupee },
      { to: '/admin/salary', label: 'Salary & Compensation', icon: IndianRupee },
    ],
  },
  {
    section: 'Non-Department Workforce',
    items: [
      { to: '/admin/workforce', label: 'Workforce Dashboard', icon: Briefcase },
      { to: '/admin/workforce/workers', label: 'All Workers', icon: Users },
      { to: '/admin/workforce/categories', label: 'Workforce Categories', icon: Layers },
      { to: '/admin/workforce/payments', label: 'Monthly Payments', icon: IndianRupee },
      { to: '/admin/workforce/history', label: 'Payment History', icon: FileText },
    ],
  },
  {
    section: 'Operations',
    items: [
      { to: '/admin/attendance', label: 'Attendance', icon: Clock },
      { to: '/admin/tasks', label: 'Tasks', icon: FolderKanban },
      { to: '/admin/meetings', label: 'Meetings', icon: Video },
      { to: '/admin/announcements', label: 'Announcements', icon: Megaphone },
      { to: '/admin/rules', label: 'Company Rules', icon: BookOpen },
      { to: '/admin/messages', label: 'Messages', icon: MessageSquare },
      { to: '/admin/reports', label: 'Reports', icon: FileText },
      { to: '/admin/managers', label: 'Managers & Perms', icon: Shield },
      { to: '/admin/settings', label: 'Settings', icon: Settings },
    ],
  },
];

const MANAGER_NAV = [
  {
    section: 'Workspace',
    items: [
      { to: '/manager/dashboard', label: 'Dashboard', icon: LayoutDashboard },
      { to: '/manager/teams', label: 'My Teams', icon: UsersRound },
      { to: '/manager/employees', label: 'Team Members', icon: Users },
      { to: '/manager/documents', label: 'Documents', icon: FolderOpen },
      { to: '/manager/requests', label: 'Team Requests', icon: GitPullRequest },
    ],
  },
  {
    section: 'Execution',
    items: [
      { to: '/manager/tasks', label: 'Tasks', icon: FolderKanban },
      { to: '/manager/meetings', label: 'Meetings', icon: Video },
      { to: '/manager/announcements', label: 'Announcements', icon: Megaphone },
      { to: '/manager/rules', label: 'Company Rules', icon: BookOpen },
      { to: '/manager/messages', label: 'Messages', icon: MessageSquare },
      { to: '/manager/attendance', label: 'Attendance', icon: Clock },
      { to: '/manager/profile', label: 'My Profile', icon: UserCircle },
    ],
  },
];

function HomeRedirect() {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={user.role === 'ADMIN' ? '/admin/dashboard' : '/manager/dashboard'} replace />;
}

export default function App() {
  return (
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <AuthProvider>
        <ToastProvider>
          <Suspense fallback={<PageLoader />}>
          <Routes>
            <Route path="/" element={<HomeRedirect />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route path="/force-password-change" element={<ForcePasswordChangePage />} />

            {/* Admin Portal */}
            <Route
              path="/admin"
              element={
                <ProtectedRoute allowedRole="ADMIN">
                  <PortalShell portalLabel="Admin Portal" navItems={ADMIN_NAV} />
                </ProtectedRoute>
              }
            >
              <Route index element={<Navigate to="dashboard" replace />} />
              <Route path="dashboard" element={<AdminDashboardPage />} />
              <Route path="employees" element={<EmployeesPage />} />
              <Route path="documents" element={<DocumentsPage />} />
              <Route path="categories" element={<CategoriesPage />} />
              <Route path="departments" element={<OrganizationPage defaultTab="departments" />} />
              <Route path="teams" element={<OrganizationPage defaultTab="teams" />} />
              <Route path="approvals" element={<RequestsApprovalsPage />} />
              <Route path="payroll" element={<UnifiedPayrollPage />} />
              <Route path="salary" element={<SalaryCompensationPage />} />
              <Route path="workforce" element={<WorkforcePage defaultTab="dashboard" />} />
              <Route path="workforce/workers" element={<WorkforcePage defaultTab="workers" />} />
              <Route path="workforce/categories" element={<WorkforcePage defaultTab="categories" />} />
              <Route path="workforce/payments" element={<WorkforcePage defaultTab="payments" />} />
              <Route path="workforce/history" element={<WorkforcePage defaultTab="history" />} />
              <Route path="attendance" element={<AttendancePage defaultTab="mark" />} />
              <Route path="tasks" element={<ProjectsTasksPage />} />
              <Route path="meetings" element={<MeetingsPage />} />
              <Route path="announcements" element={<AnnouncementsPage />} />
              <Route path="rules" element={<CompanyRulesPage />} />
              <Route path="messages" element={<MessagesPage />} />
              <Route path="reports" element={<AuditReportsDemoPage mode="audit" />} />
              <Route path="managers" element={<ManagersPermissionsPage />} />
              <Route path="settings" element={<ProfilePage />} />
            </Route>

            {/* Manager Portal */}
            <Route
              path="/manager"
              element={
                <ProtectedRoute allowedRole="MANAGER">
                  <PortalShell portalLabel="Manager Portal" navItems={MANAGER_NAV} />
                </ProtectedRoute>
              }
            >
              <Route index element={<Navigate to="dashboard" replace />} />
              <Route path="dashboard" element={<ManagerDashboardPage />} />
              <Route path="teams" element={<OrganizationPage defaultTab="teams" />} />
              <Route path="employees" element={<EmployeesPage />} />
              <Route path="documents" element={<DocumentsPage />} />
              <Route path="requests" element={<RequestsApprovalsPage />} />
              <Route path="tasks" element={<ProjectsTasksPage />} />
              <Route path="meetings" element={<MeetingsPage />} />
              <Route path="announcements" element={<AnnouncementsPage />} />
              <Route path="rules" element={<CompanyRulesPage />} />
              <Route path="messages" element={<MessagesPage />} />
              <Route path="attendance" element={<AttendancePage defaultTab="mark" />} />
              <Route path="profile" element={<ProfilePage />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
          </Suspense>
        </ToastProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
