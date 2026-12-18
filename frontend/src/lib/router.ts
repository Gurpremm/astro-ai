import { useEffect, useState } from 'react';

export function getCurrentPath(): string {
  return `${window.location.pathname}${window.location.search}`;
}

export function navigateTo(to: string): void {
  const target = to.startsWith('/') ? to : `/${to}`;
  if (getCurrentPath() === target) {
    return;
  }
  window.history.pushState({}, '', target);
  window.dispatchEvent(new PopStateEvent('popstate'));
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

export function usePathname(): string {
  const [pathname, setPathname] = useState<string>(() => window.location.pathname);

  useEffect(() => {
    const onPop = () => setPathname(window.location.pathname);
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  return pathname;
}
