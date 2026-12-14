/**
 * EduPath AI — Input & File Validation Helpers
 */
import { CONFIG } from "./config.js";

export function isValidEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email || "").trim());
}

export function validatePassword(password) {
  const val = String(password || "");
  if (val.length < 8) return "Password must be at least 8 characters.";
  if (!/[A-Za-z]/.test(val) || !/[0-9]/.test(val)) {
    return "Password must include at least one letter and one number.";
  }
  return "";
}

export function validateRequired(value, label = "This field") {
  return String(value || "").trim().length > 0 ? "" : `${label} is required.`;
}

export function validateRange(value, min, max, label = "Value") {
  const num = Number(value);
  if (Number.isNaN(num)) return `${label} must be a valid number.`;
  if (num < min || num > max) return `${label} must be between ${min} and ${max}.`;
  return "";
}

export function validateResumeFile(file) {
  if (!file) return "Please select a resume file to upload.";
  const name = String(file.name || "").toLowerCase();
  const hasAllowedExt = CONFIG.ALLOWED_RESUME_EXTENSIONS.some((ext) => name.endsWith(ext));
  if (!hasAllowedExt) {
    return `Unsupported file format. Accepted formats: ${CONFIG.ALLOWED_RESUME_EXTENSIONS.join(", ")}.`;
  }
  if (file.size <= 0) return "The selected file appears to be empty.";
  if (file.size > CONFIG.MAX_RESUME_BYTES) {
    return "File size exceeds the 5 MB limit.";
  }
  return "";
}
