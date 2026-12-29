import { useEffect, useState } from "react";
import { type Character, logout, restoreSession, type Session, verifyEmail } from "../net/api";
import { AuthScreen, type Notice } from "./AuthScreen";
import { CharacterScreen } from "./CharacterScreen";
import { GameScreen } from "./GameScreen";

/** Takes the token of a ?verify= or ?reset= link out of the address bar. */
function consume(name: string): string | null {
  const token = new URLSearchParams(location.search).get(name);
  if (token) history.replaceState(null, "", location.pathname);
  return token;
}

async function consumeVerifyLink(): Promise<Notice | null> {
  const token = consume("verify");
  if (!token) return null;
  try {
    return { kind: "good", text: (await verifyEmail(token)).detail };
  } catch (error) {
    return { kind: "bad", text: (error as Error).message };
  }
}

export function App() {
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [resetToken, setResetToken] = useState<string | null>(null);
  const [playing, setPlaying] = useState<Character | null>(null);

  useEffect(() => {
    (async () => {
      const token = consume("reset");
      if (token) return setResetToken(token);
      const result = await consumeVerifyLink();
      setNotice(result);
      setSession(result ? null : await restoreSession());
    })()
      .catch((error: Error) => setNotice({ kind: "bad", text: error.message }))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <main className="screen">Loading…</main>;
  if (!session) return <AuthScreen initialNotice={notice} resetToken={resetToken} onLogin={setSession} />;
  if (playing) return <GameScreen key={playing.id} character={playing} onLeave={() => setPlaying(null)} />;
  return (
    <CharacterScreen
      username={session.username}
      staff={session.permissions.length > 0}
      onPlay={setPlaying}
      onLogout={async () => {
        await logout();
        setNotice(null);
        setResetToken(null);
        setSession(null);
      }}
    />
  );
}
