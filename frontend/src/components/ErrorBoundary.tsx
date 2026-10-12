import { Component, type ErrorInfo, type ReactNode } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
    error: null,
  };

  public static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('LawBot ErrorBoundary caught an unhandled error:', error, errorInfo);
  }

  private handleReset = () => {
    this.setState({ hasError: false, error: null });
    window.location.reload();
  };

  public render() {
    if (this.state.hasError) {
      return (
        <div className="h-screen w-screen flex items-center justify-center bg-[#0B0F17] text-white p-6">
          <div className="max-w-md w-full p-6 rounded-2xl bg-[#111722] border border-rose-500/30 shadow-2xl text-center space-y-4">
            <div className="w-12 h-12 rounded-xl bg-rose-950/60 border border-rose-500/40 text-rose-400 flex items-center justify-center mx-auto">
              <AlertTriangle className="w-6 h-6" />
            </div>
            <div>
              <h3 className="font-sans font-bold text-lg text-white">Đã xảy ra sự cố giao diện</h3>
              <p className="text-xs text-slate-400 mt-1 leading-relaxed">
                Hệ thống gặp lỗi render không mong muốn. Dữ liệu hội thoại của bạn vẫn được lưu trữ an toàn trong cơ sở dữ liệu.
              </p>
            </div>
            {this.state.error && (
              <div className="p-3 rounded-lg bg-black/40 border border-white/5 text-left text-[11px] font-mono text-rose-300 break-words max-h-32 overflow-y-auto">
                {this.state.error.message}
              </div>
            )}
            <button
              onClick={this.handleReset}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#1A365D] hover:bg-[#1E4273] text-white text-xs font-medium transition"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Tải lại giao diện</span>
            </button>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
