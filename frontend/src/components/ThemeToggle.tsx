import { Moon, Sun } from 'lucide-react';
import { useTheme } from '../contexts/ThemeContext';

/** Polished light/dark switch. A Moon is shown in light mode (switch to dark),
 *  a Sun in dark mode (switch back to light), with a cross-fade between them. */
export default function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();
  const isDark = theme === 'dark';

  return (
    <button
      type="button"
      className="theme-toggle"
      data-mode={theme}
      onClick={toggleTheme}
      aria-label={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
      aria-pressed={isDark}
      title={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
    >
      <Sun className="theme-icon-sun" aria-hidden="true" strokeWidth={1.7} />
      <Moon className="theme-icon-moon" aria-hidden="true" strokeWidth={1.7} />
    </button>
  );
}
