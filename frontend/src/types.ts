export type Role = "admin" | "member";

export interface User {
  id: number;
  username: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface Project {
  id: number;
  name: string;
  slug: string;
  repo_url: string;
  branch: string;
  db_url: string | null;
  status: "idle" | "deploying" | "active" | "error" | string;
  last_deploy_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AuditEntry {
  id: number;
  user_id: number | null;
  username: string;
  action: string;
  target: string;
  details: string;
  ip: string | null;
  created_at: string;
}

export interface SettingsInfo {
  deploy_root: string;
  proxy_network: string;
  panel_container_name: string;
  panel_internal_port: number;
  panel_caddy_container_name: string;
  project_caddy_container_name: string;
  project_upstream_port: number;
  database_configured: boolean;
}

export interface Deployment {
  id: number;
  project_id: number;
  user_id: number | null;
  repo_url: string;
  branch: string;
  action: string;
  reset_db: boolean;
  wipe_volumes: boolean;
  status: "running" | "success" | "failed" | string;
  commit_sha: string | null;
  started_at: string;
  finished_at: string | null;
}
