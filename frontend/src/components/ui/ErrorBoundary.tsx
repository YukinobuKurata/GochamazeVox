import { Component, type ErrorInfo, type ReactNode } from 'react';
import { getActiveLocale, translate } from '../../i18n';

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  error: Error | null;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // Keep console error visible in DevTools for debugging
    console.error('GochamazeVox UI render error:', error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      const locale = getActiveLocale();
      return (
        <div
          style={{
            minHeight: '100vh',
            display: 'grid',
            placeItems: 'center',
            padding: 24,
            background: 'var(--bg)',
            color: 'var(--text)',
          }}
        >
          <div className="card" style={{ maxWidth: 560, width: '100%' }}>
            <div className="card-title">{translate(locale, 'errorBoundary.title')}</div>
            <div className="callout-danger" role="alert">
              {this.state.error.message || String(this.state.error)}
            </div>
            <div className="muted" style={{ fontSize: 12, marginBottom: 12 }}>
              {translate(locale, 'errorBoundary.hint')}
            </div>
            <button
              type="button"
              className="primary"
              onClick={() => window.location.reload()}
            >
              {translate(locale, 'errorBoundary.reload')}
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
