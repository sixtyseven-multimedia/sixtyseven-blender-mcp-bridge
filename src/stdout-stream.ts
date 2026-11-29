// Protokollkanal auf Dateideskriptor 1, geschrieben über den Datei-Thread von Node.
//
// Grund (gemessen unter Windows mit Node 22 und 26): process.stdout schreibt Pipes synchron. Liest die
// Gegenstelle nicht, blockiert der ganze Prozess; er bemerkt dann weder das Ende von stdin noch läuft
// die Zwangsfrist (LZ5). Mit fs.write bleibt die Ereignisschleife frei.
import { write } from "node:fs";
import { Writable } from "node:stream";

const STDOUT_FD = 1;
const RETRY_MS = 5;

export interface ProtocolStream {
  stream: Writable;
  /** Wahr, solange ein Schreibvorgang läuft. Dann würde process.exit auf ihn warten. */
  isBlocked: () => boolean;
}

export const createProtocolStream = (fd: number = STDOUT_FD): ProtocolStream => {
  let busy = false;
  const stream = new Writable({
    write(chunk: Buffer, _encoding, callback) {
      let offset = 0;
      busy = true;
      const next = (): void => {
        write(fd, chunk, offset, chunk.length - offset, null, (error, written) => {
          if (error) {
            if (error.code === "EAGAIN") {
              setTimeout(next, RETRY_MS);
              return;
            }
            busy = false;
            callback(error);
            return;
          }
          offset += written;
          if (offset < chunk.length) {
            next();
            return;
          }
          busy = false;
          callback();
        });
      };
      next();
    }
  });
  return { stream, isBlocked: () => busy };
};
