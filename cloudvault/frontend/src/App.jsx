import { Cloud, HardDrive, ShieldCheck } from "lucide-react";
import CloudVault from "./pages/CloudVault.jsx";

export default function App() {
  return (
    <div className="cloudvault-app">
      <header className="cloudvault-header">
        <a className="cloudvault-brand" href="/" aria-label="CloudVault home">
          <span className="cloudvault-brand-mark"><Cloud size={18} /></span>
          <span><strong>CloudVault</strong><small>Document workspace</small></span>
        </a>
        <div className="cloudvault-header-status">
          <span><HardDrive size={14} /> Storage backend</span>
          <span><ShieldCheck size={14} /> SHA-256 integrity</span>
        </div>
      </header>
      <main className="cloudvault-content"><CloudVault /></main>
      <footer className="cloudvault-footer">
        <span>CloudVault <span>·</span> Document workspace</span>
        <span>Part of Cloud Disaster Recovery and Backup Automation</span>
      </footer>
    </div>
  );
}
