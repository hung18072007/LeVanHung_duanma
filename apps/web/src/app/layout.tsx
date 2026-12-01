import type { Metadata, Viewport } from "next";
import { Inter, JetBrains_Mono, Plus_Jakarta_Sans } from "next/font/google";

import { ClientProviders } from "@/components/shell/ClientProviders";
import { PwaRegistrar } from "@/components/shell/PwaRegistrar";

import "./globals.css";

const plusJakarta = Plus_Jakarta_Sans({
  subsets: ["latin", "vietnamese"],
  variable: "--font-display",
  display: "swap",
});

const inter = Inter({
  subsets: ["latin", "vietnamese"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "VYRO Social — Sáng tạo, Kết nối & AI Studio",
  description:
    "Hệ sinh thái mạng xã hội video ngắn, hình ảnh, trình chỉnh sửa trực tiếp và trợ lý AI Co-Creator.",
  manifest: "/manifest.webmanifest",
  icons: {
    icon: "/icon.svg",
  },
};

export const viewport: Viewport = {
  themeColor: "#09090D",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="vi"
      className={`${plusJakarta.variable} ${inter.variable} ${jetbrainsMono.variable}`}
    >
      <body className="font-sans antialiased bg-canvas text-ink-primary">
        <PwaRegistrar />
        <ClientProviders>{children}</ClientProviders>
      </body>
    </html>
  );
}
