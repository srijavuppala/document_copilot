type ClientEnv = {
  apiBaseUrl: string
  supabaseUrl: string
  supabaseAnonKey: string
}

function readRequiredEnv(name: string): string {
  const value = import.meta.env[name]
  if (typeof value !== "string" || value.trim() === "") {
    throw new Error(`${name} must be set`)
  }
  return value.trim()
}

function readHttpUrl(name: string): string {
  const value = readRequiredEnv(name)
  let url: URL

  try {
    url = new URL(value)
  } catch {
    throw new Error(`${name} must be a valid URL`)
  }

  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new Error(`${name} must start with http:// or https://`)
  }

  return value.replace(/\/+$/, "")
}

function readSupabaseUrl(): string {
  const value = readHttpUrl("VITE_SUPABASE_URL")

  if (!value.startsWith("https://") || !value.endsWith(".supabase.co")) {
    throw new Error("VITE_SUPABASE_URL must be a Supabase project URL")
  }

  return value
}

function readSupabaseAnonKey(): string {
  return readRequiredEnv("VITE_SUPABASE_ANON_KEY")
}

export const env: ClientEnv = {
  apiBaseUrl: readHttpUrl("VITE_API_BASE_URL"),
  supabaseUrl: readSupabaseUrl(),
  supabaseAnonKey: readSupabaseAnonKey(),
}
