import { useEffect, useState } from "react";
import { BITS, cam, clock, formatsHere, LONGEST_MS, type Recording } from "../game/cam";
import { Window } from "./Window";

function useCam(): void {
  const [, refresh] = useState(0);
  useEffect(() => cam.on(() => refresh((n) => n + 1)), []);
}

const megabytes = (bytes: number) => `${(bytes / 1e6).toLocaleString("en", { maximumFractionDigits: 1 })} MB`;

interface Props {
  onStart: () => void;
  onClose: () => void;
}

/** Records the whole window as a video, and keeps what you recorded until the game is closed. */
export function CamWindow({ onStart, onClose }: Props) {
  useCam();
  const [playing, setPlaying] = useState<number | null>(null);
  const [leaving, setLeaving] = useState<number | null>(null); // asks once more before something is gone
  const shown = cam.recordings.find(({ id }) => id === playing);
  function remove(recording: Recording) {
    if (!recording.saved && leaving !== recording.id) return setLeaving(recording.id);
    if (playing === recording.id) setPlaying(null);
    cam.remove(recording);
  }
  return (
    <Window title="Cam" className="cam" onClose={onClose}>
      <div className="buttons">
        {cam.recording ? (
          <button className="primary" onClick={() => cam.stop()}>
            Stop recording
          </button>
        ) : (
          <button className="primary" disabled={!formatsHere().length} onClick={onStart}>
            Record
          </button>
        )}
        {cam.since !== null && <Time since={cam.since} />}
      </div>
      <p className="muted">
        {cam.note || "The video shows everything in this window: the world, all open panels and the chat, private messages too if that tab is open."} It records up to {LONGEST_MS / 60_000} minutes, at most{" "}
        {Math.round((BITS / 8e6) * 60)} MB for each, and YouTube takes the file as it is.
      </p>
      {(cam.problem || !formatsHere().length) && <p className="bad">{cam.problem || "This browser cannot record video."}</p>}
      {shown && <video key={shown.id} src={shown.url} controls autoPlay />}
      {cam.recordings.length > 0 && (
        <>
          <ul className="rows">
            {cam.recordings.map((recording) => (
              <li key={recording.id}>
                <span>
                  {recording.name}
                  <small className="under">
                    {clock(recording.ms)}, {megabytes(recording.size)}
                    {recording.saved && ", saved"}
                  </small>
                </span>
                <button aria-pressed={playing === recording.id} onClick={() => setPlaying(playing === recording.id ? null : recording.id)}>
                  Play
                </button>
                <button onClick={() => cam.save(recording)}>Save</button>
                <button onClick={() => remove(recording)}>{leaving === recording.id ? "Really?" : "Delete"}</button>
              </li>
            ))}
          </ul>
          {cam.recordings.some(({ saved }) => !saved) && <p className="muted">Save what you want to keep: the rest is gone when you close the game.</p>}
        </>
      )}
    </Window>
  );
}

const Time = ({ since }: { since: number }) => (
  <span className="recording" role="timer">
    {clock(performance.now() - since)}
  </span>
);

/** Shows that it is recording, whatever is open. A click stops it. */
export function CamLight({ onStopped }: { onStopped: () => void }) {
  useCam();
  if (cam.since === null) return null;
  return (
    <button className="panel cam-light" title="Stop recording" onClick={() => (cam.stop(), onStopped())}>
      <Time since={cam.since} />
    </button>
  );
}
