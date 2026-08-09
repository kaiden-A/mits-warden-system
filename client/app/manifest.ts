import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Log Tugas — MITSAI",
    short_name: "Log Tugas",
    description:
      "Sistem Laporan & Semakan Warden — Maahad Integrasi Tahfiz Selangor Alam Impian (MITSAI)",
    start_url: "/",
    display: "standalone",
    background_color: "#F6F8F7",
    theme_color: "#0B4A2E",
    icons: [
      {
        src: "/icons/icon-192x192.png",
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: "/icons/icon-512x512.png",
        sizes: "512x512",
        type: "image/png",
      },
      {
        src: "/icons/apple-touch-icon.png",
        sizes: "180x180",
        type: "image/png",
      },
    ],
  };
}