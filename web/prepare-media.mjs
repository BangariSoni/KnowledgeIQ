// Publish only the allowlisted fictional examples. Keep manual versions consistent across checkout platforms.
import { copyFile, readFile, writeFile } from 'node:fs/promises';

const shared = '../samples/eligibility/library/shared/';
await copyFile(shared + 'training.vtt', 'public/training.vtt');
await copyFile('../samples/feasibility/review.pdf', 'public/review.pdf');
const text = await readFile(shared + 'manual.md', 'utf8');
await writeFile('public/manual.md', text.replaceAll('\r\n', '\n'));
