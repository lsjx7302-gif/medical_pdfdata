/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue'

  const component: DefineComponent<object, object, unknown>
  export default component
}

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string
  readonly VITE_FEATURE_ARTIFACT_VIEWER?: string
  readonly VITE_FEATURE_PATIENT_EDIT_REVIEWER?: string
  readonly VITE_FEATURE_EXTRACTION_UPLOAD?: string
  readonly VITE_FEATURE_SYSTEM_STATUS?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
