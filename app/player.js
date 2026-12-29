// Drafts carry raw MP4. Reviewed clips prefix it with two big-endian uint32 fields and UTF-8 WebVTT.
export default function player({data, parentElement}) {
  const bytes = data instanceof Uint8Array ? data : new Uint8Array(data);
  const header = new DataView(bytes.buffer, bytes.byteOffset, 8);
  const offset = framed ? 8 + header.getUint32(0) : 0;
  const start = framed ? header.getUint32(4) / 1000 : 0;
  const video = document.createElement('video');
  video.controls = video.playsInline = true;
  video.style.width = '100%';
  const media = URL.createObjectURL(new Blob([bytes.subarray(offset)], {type:'video/mp4'}));
  let subtitles;
  if (offset > 8) {
    const track = document.createElement('track');
    track.default = true;
    track.kind = 'captions';
    track.label = 'Transcript';
    track.srclang = 'en';
    subtitles = URL.createObjectURL(new Blob([bytes.subarray(8, offset)], {type:'text/vtt'}));
    track.src = subtitles;
    video.append(track);
  }
  video.src = media;
  if (start) video.addEventListener('loadedmetadata', () => { video.currentTime = start; }, {once:true});
  parentElement.append(video);
  return () => {
    video.pause();
    video.removeAttribute('src');
    video.load();
    video.remove();
    URL.revokeObjectURL(media);
    if (subtitles) URL.revokeObjectURL(subtitles);
  };
}
