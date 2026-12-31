import { NavLink, Outlet, Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  Activity,
  Bell,
  Bookmark,
  BriefcaseBusiness,
  ClipboardList,
  Home,
  LogIn,
  PlusCircle,
  Search,
  Settings,
  ShieldCheck,
  UserRound,
  type LucideIcon,
} from 'lucide-react'
import { useSession } from '../../features/auth/SessionProvider'
import { useUnreadCount } from '../../features/notifications/queries'
import { LanguageSync } from '../../features/account/LanguageSync'
import { EmailVerificationBanner } from '../../features/account/EmailVerificationBanner'
import { cn } from '../../lib/cn'
import { LanguageSelect, ThemeToggle } from './Preferences'

interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  end?: boolean
  prominent?: boolean
}

function useMobileNav(): NavItem[] {
  const { t } = useTranslation()
  return [
    { to: '/', label: t('nav.home'), icon: Home, end: true },
    { to: '/search', label: t('nav.search'), icon: Search },
    { to: '/post', label: t('nav.post'), icon: PlusCircle, prominent: true },
    { to: '/my-work', label: t('nav.myWork'), icon: ClipboardList },
    { to: '/profile', label: t('nav.profile'), icon: UserRound },
  ]
}

function useDesktopNav(isAdmin: boolean): NavItem[] {
  const { t } = useTranslation()
  const items: NavItem[] = [
    { to: '/', label: t('nav.home'), icon: Home, end: true },
    { to: '/search', label: t('nav.search'), icon: Search },
    { to: '/saved', label: t('nav.saved'), icon: Bookmark },
    { to: '/my-work', label: t('nav.applications'), icon: ClipboardList },
    { to: '/my-work/postings', label: t('nav.postings'), icon: BriefcaseBusiness },
    { to: '/activity', label: t('nav.activity'), icon: Activity },
    { to: '/profile', label: t('nav.profile'), icon: UserRound },
    { to: '/settings', label: t('nav.settings'), icon: Settings },
  ]
  if (isAdmin) items.push({ to: '/admin', label: t('nav.admin'), icon: ShieldCheck })
  return items
}

function NotificationBell() {
  const { t } = useTranslation()
  const unread = useUnreadCount()
  const count = unread.data?.unread_count ?? 0
  const label = count ? t('notifications.bellUnread', { count }) : t('nav.notifications')
  return (
    <NavLink
      to="/notifications"
      aria-label={label}
      title={label}
      className="relative inline-flex min-h-10 min-w-10 items-center justify-center rounded-lg border border-line bg-surface-raised hover:bg-surface-sunken"
    >
      <Bell aria-hidden className="size-5" />
      {count > 0 && (
        <span aria-hidden data-testid="unread-badge" className="absolute -right-1.5 -top-1.5 min-w-5 rounded-full bg-danger px-1 text-center text-xs font-bold leading-5 text-white">
          {count > 99 ? '99+' : count}
        </span>
      )}
    </NavLink>
  )
}

function TopBar() {
  const { t } = useTranslation()
  const { status, user } = useSession()
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface-raised/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-2 px-3 sm:gap-3 sm:px-4">
        <Link to="/" className="flex items-center gap-1.5 text-base font-extrabold text-brand sm:gap-2 sm:text-lg">
          <BriefcaseBusiness aria-hidden className="size-5 max-[399px]:hidden sm:size-6" />
          <span>{t('app.name')}</span>
        </Link>
        <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
          <LanguageSelect compact />
          <span className="max-[349px]:hidden">
            <ThemeToggle />
          </span>
          {status === 'authenticated' ? (
            <>
              <NotificationBell />
              <span className="hidden max-w-40 truncate text-sm font-semibold md:inline" data-testid="account-name">
                {user?.full_name}
              </span>
            </>
          ) : (
            <Link
              to="/login"
              className="inline-flex min-h-10 items-center gap-2 whitespace-nowrap rounded-lg bg-brand px-2.5 text-sm sm:px-3 font-semibold text-on-brand hover:bg-brand-strong"
            >
              <LogIn aria-hidden className="hidden size-4 sm:block" />
              {t('auth.signIn')}
            </Link>
          )}
        </div>
      </div>
    </header>
  )
}

function Sidebar() {
  const { t } = useTranslation()
  const { user } = useSession()
  const items = useDesktopNav(!!user?.is_admin)
  return (
    <nav aria-label={t('nav.primary')} className="sticky top-16 hidden h-[calc(100dvh-4rem)] w-60 shrink-0 flex-col gap-1 overflow-y-auto border-r border-line p-3 lg:flex">
      <Link
        to="/post"
        className="mb-3 inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-brand px-4 font-semibold text-on-brand hover:bg-brand-strong"
      >
        <PlusCircle aria-hidden className="size-5" />
        {t('nav.postJob')}
      </Link>
      {items.map(item => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end ?? item.to === '/my-work'}
          className={({ isActive }) =>
            cn(
              'flex min-h-11 items-center gap-3 rounded-xl px-3 font-medium',
              isActive ? 'bg-brand-soft text-brand-strong' : 'text-ink hover:bg-surface-sunken',
              item.to === '/admin' && 'mt-3 border border-warning/40',
            )
          }
        >
          <item.icon aria-hidden className="size-5" />
          {item.label}
        </NavLink>
      ))}
    </nav>
  )
}

function BottomNav() {
  const { t } = useTranslation()
  const items = useMobileNav()
  return (
    <nav
      aria-label={t('nav.primary')}
      className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface-raised pb-[env(safe-area-inset-bottom)] lg:hidden"
    >
      <ul className="mx-auto grid max-w-xl grid-cols-5">
        {items.map(item => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                cn(
                  'flex min-h-16 flex-col items-center justify-center gap-0.5 text-xs font-semibold',
                  isActive ? 'text-brand' : 'text-ink-muted',
                )
              }
            >
              {({ isActive }) => (
                <>
                  <span
                    className={cn(
                      'flex items-center justify-center rounded-full',
                      item.prominent ? 'size-10 bg-brand text-on-brand shadow' : 'size-7',
                      isActive && !item.prominent && 'bg-brand-soft',
                    )}
                  >
                    <item.icon aria-hidden className={item.prominent ? 'size-6' : 'size-5'} />
                  </span>
                  <span className="max-w-full truncate px-1">{item.label}</span>
                </>
              )}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}

export function AppShell() {
  const { t } = useTranslation()
  return (
    <div className="min-h-dvh">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-brand focus:px-4 focus:py-2 focus:text-on-brand"
      >
        {t('nav.skipToContent')}
      </a>
      <LanguageSync />
      <TopBar />
      <div className="mx-auto flex max-w-7xl">
        <Sidebar />
        <main id="main" tabIndex={-1} className="min-w-0 flex-1 px-4 pb-28 pt-5 outline-none lg:pb-10">
          <EmailVerificationBanner />
          <Outlet />
        </main>
      </div>
      <BottomNav />
    </div>
  )
}
