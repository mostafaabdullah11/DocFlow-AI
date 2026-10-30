/// <reference types="vite/client" />

// ==========================================
// DOCFLOW AI - VITE ENVIRONMENT TYPES
// ==========================================
//
// Project: DocFlow AI
// Sprint: 1
//
// Purpose:
// Define environment variables available
// inside the React + TypeScript application.
//
// ==========================================


// ==========================================
// ENVIRONMENT VARIABLES
// ==========================================
//
// VITE_API_BASE_URL:
//
// URL of the FastAPI Backend.
//
// Example:
// http://localhost:8000
//
// This variable is optional because
// api.ts provides a local fallback.
//
// ==========================================

interface ImportMetaEnv {

  readonly VITE_API_BASE_URL?: string;

}