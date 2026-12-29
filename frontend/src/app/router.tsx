import { createBrowserRouter, type RouteObject } from 'react-router-dom'
import { AppShell } from '../components/layout/AppShell'
import { RedirectIfAuthenticated, RequireAdmin, RequireAuth } from '../routes/guards'
import { HomePage } from '../features/home/HomePage'
import { NotFoundPage } from '../features/common/StatusPages'
import { LoginNotice, Root, RouteFallback } from './RootLayout'

// Secondary screens are code-split so the first load stays small on slow networks.
const lazy = <T extends Record<string, unknown>>(load: () => Promise<T>, name: keyof T) => () =>
  load().then(m => ({ Component: m[name] as React.ComponentType }))

const account = () => import('../features/account/ProfilePages')
const employer = () => import('../features/employer/PostJobPage')

const lazyLogin = () =>
  import('../features/auth/AuthPages').then(m => ({
    Component: () => (
      <>
        <LoginNotice />
        <m.LoginPage />
      </>
    ),
  }))

export const routes: RouteObject[] = [
  {
    element: <Root />,
    hydrateFallbackElement: <RouteFallback />,
    children: [
      {
        element: <AppShell />,
        children: [
          // Public: conventional browsing works without an account.
          { index: true, element: <HomePage /> },
          { path: 'search', lazy: lazy(() => import('../features/search/SearchPage'), 'SearchPage') },
          { path: 'privacy', lazy: lazy(() => import('../features/privacy/PrivacyPage'), 'PrivacyPage') },
          { path: 'jobs/:jobId', lazy: lazy(() => import('../features/jobs/JobDetailsPage'), 'JobDetailsPage') },
          {
            element: <RedirectIfAuthenticated />,
            children: [
              { path: 'login', lazy: lazyLogin },
              { path: 'forgot-password', lazy: lazy(() => import('../features/auth/ForgotPasswordPage'), 'ForgotPasswordPage') },
              { path: 'register', lazy: lazy(() => import('../features/auth/AuthPages'), 'RegisterPage') },
            ],
          },
          {
            element: <RequireAuth />,
            children: [
              { path: 'welcome', lazy: lazy(() => import('../features/onboarding/WelcomePage'), 'WelcomePage') },
              { path: 'profile', lazy: lazy(account, 'ProfilePage') },
              { path: 'profile/edit', lazy: lazy(account, 'ProfileEditPage') },
              { path: 'profile/skills', lazy: lazy(account, 'SkillsPage') },
              { path: 'settings', lazy: lazy(() => import('../features/account/SettingsPage'), 'SettingsPage') },
              { path: 'verify-email', lazy: lazy(() => import('../features/account/EmailVerification'), 'VerifyEmailPage') },
              { path: 'voice', lazy: lazy(() => import('../features/voice/VoiceSearchPage'), 'VoiceSearchPage') },
              { path: 'saved', lazy: lazy(() => import('../features/engagement/SavedJobsPage'), 'SavedJobsPage') },
              { path: 'post', lazy: lazy(employer, 'PostJobPage') },
              { path: 'my-work', lazy: lazy(() => import('../features/applications/MyApplicationsPage'), 'MyApplicationsPage') },
              { path: 'my-work/postings', lazy: lazy(() => import('../features/employer/MyPostingsPage'), 'MyPostingsPage') },
              { path: 'my-work/postings/:jobId/edit', lazy: lazy(employer, 'EditJobPage') },
              { path: 'my-work/postings/:jobId/applicants', lazy: lazy(() => import('../features/employer/ApplicantsPage'), 'ApplicantsPage') },
              { path: 'activity', lazy: lazy(() => import('../features/activity/ActivityPage'), 'ActivityPage') },
              { path: 'notifications', lazy: lazy(() => import('../features/notifications/NotificationsPage'), 'NotificationsPage') },
            ],
          },
          {
            path: 'admin',
            element: <RequireAdmin />,
            children: [{ index: true, lazy: lazy(() => import('../features/admin/AdminPage'), 'AdminPage') }],
          },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
]

export function createRouter() {
  return createBrowserRouter(routes)
}
