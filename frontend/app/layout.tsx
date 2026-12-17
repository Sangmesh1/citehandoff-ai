import type { Metadata } from "next";
import type { ReactNode } from "react";
import Link from "next/link";
import "@fontsource-variable/manrope";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "CiteHandoff AI", template: "%s · CiteHandoff AI" },
  robots: { index: false, follow: false },
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Link href="/" prefetch={false} className="wordmark" style={{color:"inherit",textDecoration:"none"}}>
          <svg aria-hidden="true" viewBox="0 0 40 40" width="38" height="38">
            <path fill="currentColor" d="M1 12Q1 2 11 2H29Q39 2 39 12V26Q39 36 29 36H17L7 40V35Q1 33 1 26Z"/>
            <path fill="white" d="M9 13h9v8l-5 6H9l4-6H9Zm13 0h9v8l-5 6h-4l4-6h-4Z"/>
          </svg>
          <span>CiteHandoff <b>AI</b></span>
        </Link>
        {children}
      </body>
    </html>
  );
}
