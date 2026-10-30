// ==========================================
// DOCFLOW AI - VITE CONFIGURATION
// ==========================================
//
// Project: DocFlow AI
// Sprint: 1
//
// Frontend:
// React + TypeScript
//
// Build Tool:
// Vite
//
// Purpose:
// Configure React integration,
// local development server,
// and production build.
//
// ==========================================


// ==========================================
// IMPORT VITE CONFIGURATION
// ==========================================

import {
  defineConfig,
} from "vite";


// ==========================================
// IMPORT REACT PLUGIN
// ==========================================

import react from "@vitejs/plugin-react";


// ==========================================
// EXPORT VITE CONFIGURATION
// ==========================================

export default defineConfig({


  // ========================================
  // REACT PLUGIN
  // ========================================

  plugins: [

    react(),

  ],


  // ========================================
  // DEVELOPMENT SERVER
  // ========================================

  server: {

    // Bind to the local computer only.

    host: "127.0.0.1",


    // Frontend development port.

    port: 5173,


    // Do not automatically switch ports.

    strictPort: true,


    // Do not automatically open the browser.

    open: false,

  },


  // ========================================
  // PRODUCTION BUILD
  // ========================================

  build: {

    // Production output directory.

    outDir: "dist",


    // Generated asset directory.

    assetsDir: "assets",


    // Disable public source maps
    // in the production output.

    sourcemap: false,

  },

});