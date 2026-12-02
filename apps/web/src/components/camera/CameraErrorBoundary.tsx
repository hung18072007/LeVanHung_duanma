"use client";

import { AlertTriangle, RotateCcw } from "lucide-react";
import Link from "next/link";
import React from "react";

import { Button } from "@/components/ui/Button";

interface Props {
  children: React.ReactNode;
}

interface State {
  hasError: boolean;
  message: string;
}

export class CameraErrorBoundary extends React.Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      message: error?.message || "Đã xảy ra sự cố không mong muốn trong Camera Studio.",
    };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-dvh items-center justify-center bg-[#09090F] px-4 text-white">
          <div className="max-w-md rounded-3xl border border-white/10 bg-[#12121C] p-6 text-center space-y-4">
            <AlertTriangle className="mx-auto h-10 w-10 text-amber-400" />
            <h2 className="font-display text-lg font-bold">Camera Studio gặp gián đoạn</h2>
            <p className="text-sm text-zinc-400">{this.state.message}</p>
            <div className="flex flex-wrap justify-center gap-3 pt-2">
              <Button
                variant="secondary"
                onClick={() => this.setState({ hasError: false, message: "" })}
              >
                <RotateCcw className="h-4 w-4" /> Khởi động lại
              </Button>
              <Link href="/create">
                <Button>Quay lại Create Post</Button>
              </Link>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
