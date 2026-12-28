import React from "react";

export default function PardaLogo({ size = 34 }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width={size}
      height={size}
      viewBox="0 0 44 44"
      fill="none"
      role="img"
      aria-label="Parda privacy shield logo"
      className="parda-logo"
    >
      <defs>
        <linearGradient id="pardaLogoGrad" x1="4" y1="4" x2="40" y2="40" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#2563eb" />
          <stop offset="100%" stopColor="#1e3a8a" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="40" height="40" rx="11" fill="url(#pardaLogoGrad)" />
      <path
        d="M22 9.5L32.5 13.5V22.2C32.5 28.1 27.9 32.8 22 34.8C16.1 32.8 11.5 28.1 11.5 22.2V13.5L22 9.5Z"
        fill="#ffffff"
        fillOpacity="0.16"
        stroke="#ffffff"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path
        d="M14.5 17.2C17.2 19.6 20.1 19.6 22 17.6C23.9 19.6 26.8 19.6 29.5 17.2"
        stroke="#bfdbfe"
        strokeWidth="1.9"
        strokeLinecap="round"
      />
      <path
        d="M22 20.5V28.5M18 24.5H26"
        stroke="#ffffff"
        strokeWidth="2.3"
        strokeLinecap="round"
      />
    </svg>
  );
}
