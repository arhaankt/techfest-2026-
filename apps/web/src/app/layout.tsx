import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "TideLoop OS 2.0 | SEA_CURE",
    template: "%s | TideLoop OS 2.0",
  },
  description:
    "SEA_CURE integrated environmental intelligence platform — Municipal Operations Command Centre and TideLoop Field PWA.",
  applicationName: "TideLoop OS 2.0",
  manifest: "/manifest.webmanifest",
};

export const viewport: Viewport = {
  themeColor: "#0B1120",
  colorScheme: "dark",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-dvh bg-[#0B1120] text-slate-100 antialiased selection:bg-cyan-400/25 selection:text-cyan-100">
        {children}
      </body>
    </html>
  );
}
