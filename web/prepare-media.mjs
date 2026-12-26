// Copy only the approved public caption file into the Angular build boundary.
import { copyFile } from 'node:fs/promises';

await copyFile('../samples/eligibility/library/shared/training.vtt', 'public/training.vtt');
