import { initializeApp } from "firebase/app";
import {
  getAuth,
  GoogleAuthProvider,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
  onAuthStateChanged,
} from "firebase/auth";

// NOTE: Firebase client SDK is used ONLY for Researcher Authentication.
// Firestore is NEVER accessed from the browser (blocked by firestore.rules).

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY || "",
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || "",
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID || "",
  appId: import.meta.env.VITE_FIREBASE_APP_ID || "",
};

export const isFirebaseConfigured = Boolean(
  firebaseConfig.apiKey && firebaseConfig.authDomain && firebaseConfig.projectId
);

let authInstance = null;
if (isFirebaseConfigured) {
  const app = initializeApp(firebaseConfig);
  authInstance = getAuth(app);
}

export function subscribeAuth(callback) {
  if (!authInstance) {
    callback(null);
    return () => {};
  }
  return onAuthStateChanged(authInstance, callback);
}

export async function loginWithEmail(email, password) {
  if (!authInstance) throw new Error("Firebase web config not provided in VITE_FIREBASE_* env vars.");
  return signInWithEmailAndPassword(authInstance, email, password);
}

export async function loginWithGoogle() {
  if (!authInstance) throw new Error("Firebase web config not provided in VITE_FIREBASE_* env vars.");
  return signInWithPopup(authInstance, new GoogleAuthProvider());
}

export async function logoutResearcher() {
  if (!authInstance) return;
  await signOut(authInstance);
}

export async function getIdTokenOrNull() {
  if (!authInstance || !authInstance.currentUser) return null;
  return authInstance.currentUser.getIdToken();
}
