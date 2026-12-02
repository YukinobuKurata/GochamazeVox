import { Component, type ErrorInfo, type ReactNode } from 'react';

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
            <div className="card-title">画面表示エラーが発生しました</div>
            <div className="callout-danger" role="alert">
              {this.state.error.message || String(this.state.error)}
            </div>
            <div className="muted" style={{ fontSize: 12, marginBottom: 12 }}>
              ページを再読み込みしても解消しない場合は、開発者ツール（F12）のコンソール出力をご確認ください。
            </div>
            <button
              type="button"
              className="primary"
              onClick={() => window.location.reload()}
            >
              ページを再読み込み
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
