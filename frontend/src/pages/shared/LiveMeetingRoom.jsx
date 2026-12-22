import { useCallback, useEffect, useRef, useState } from 'react';
import { Mic, MicOff, Video, VideoOff, PhoneOff, Users, MonitorUp, RefreshCw, AlertTriangle } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';

const ICE_SERVERS = [{ urls: 'stun:stun.l.google.com:19302' }];

function describeMediaError(err) {
  if (!err) return 'Unable to access camera or microphone.';
  if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
    return 'Camera/microphone permission was denied. Allow access in your browser site settings and click Retry.';
  }
  if (err.name === 'NotFoundError' || err.name === 'DevicesNotFoundError') {
    return 'No camera or microphone device was detected on this machine.';
  }
  if (err.name === 'NotReadableError' || err.name === 'TrackStartError') {
    return 'Camera or microphone is currently in use by another application.';
  }
  return err.message || 'Unable to initialize media devices.';
}

export default function LiveMeetingRoom({ meeting, onClose }) {
  const { user } = useAuth();
  const toast = useToast();
  const localVideoRef = useRef(null);
  const localStreamRef = useRef(null);
  const screenStreamRef = useRef(null);
  const wsRef = useRef(null);
  const pcsRef = useRef({});

  const [micOn, setMicOn] = useState(true);
  const [camOn, setCamOn] = useState(true);
  const [sharing, setSharing] = useState(false);
  const [mediaError, setMediaError] = useState('');
  const [connStatus, setConnStatus] = useState('Connecting signaling…');
  const [remotePeers, setRemotePeers] = useState({});
  const [seconds, setSeconds] = useState(0);

  const isHost = user?.role === 'ADMIN';

  const initLocalMedia = useCallback(async () => {
    setMediaError('');
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setMediaError('Browser mediaDevices API is unavailable. Use http://localhost:5173 or HTTPS.');
      return null;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
      localStreamRef.current?.getTracks().forEach((t) => t.stop());
      localStreamRef.current = stream;
      if (localVideoRef.current) {
        localVideoRef.current.srcObject = stream;
        localVideoRef.current.play().catch(() => {});
      }
      setMicOn(true);
      setCamOn(true);
      // Replace tracks on any existing peer connections
      const vt = stream.getVideoTracks()[0];
      const at = stream.getAudioTracks()[0];
      Object.values(pcsRef.current).forEach((pc) => {
        pc.getSenders().forEach((sender) => {
          if (sender.track?.kind === 'video' && vt) sender.replaceTrack(vt);
          if (sender.track?.kind === 'audio' && at) sender.replaceTrack(at);
        });
      });
      return stream;
    } catch (err) {
      setMediaError(describeMediaError(err));
      return null;
    }
  }, []);

  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    let active = true;
    const token = localStorage.getItem('rajevo_token') || sessionStorage.getItem('rajevo_token') || '';

    async function connectRoom() {
      await initLocalMedia();
      if (!active) return;

      const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const ws = new WebSocket(`${proto}://${window.location.host}/api/engagement/meetings/${meeting.id}/ws?token=${encodeURIComponent(token)}`);
      wsRef.current = ws;

      const createPeer = (peerId) => {
        if (pcsRef.current[peerId]) return pcsRef.current[peerId];
        const pc = new RTCPeerConnection({ iceServers: ICE_SERVERS });
        if (localStreamRef.current) {
          localStreamRef.current.getTracks().forEach((track) => pc.addTrack(track, localStreamRef.current));
        }
        pc.onicecandidate = (e) => {
          if (e.candidate && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'ice-candidate', target_user_id: peerId, candidate: e.candidate }));
          }
        };
        pc.ontrack = (e) => {
          const [remoteStream] = e.streams;
          if (remoteStream) {
            setRemotePeers((prev) => ({ ...prev, [peerId]: remoteStream }));
          }
        };
        pc.onconnectionstatechange = () => {
          if (pc.connectionState === 'failed') setConnStatus('ICE connection failed (check TURN server)');
        };
        pcsRef.current[peerId] = pc;
        return pc;
      };

      ws.onopen = () => setConnStatus('Signaling Connected');
      ws.onerror = () => setConnStatus('Signaling server unavailable');
      ws.onclose = () => setConnStatus('Disconnected');

      ws.onmessage = async (ev) => {
        const data = JSON.parse(ev.data);
        const fromId = data.from_user_id || data.user_id;
        if (!fromId) return;

        if (data.type === 'peer_joined') {
          const pc = createPeer(fromId);
          const offer = await pc.createOffer();
          await pc.setLocalDescription(offer);
          ws.send(JSON.stringify({ type: 'offer', target_user_id: fromId, sdp: offer }));
        } else if (data.type === 'offer') {
          const pc = createPeer(fromId);
          await pc.setRemoteDescription(new RTCSessionDescription(data.sdp));
          const answer = await pc.createAnswer();
          await pc.setLocalDescription(answer);
          ws.send(JSON.stringify({ type: 'answer', target_user_id: fromId, sdp: answer }));
        } else if (data.type === 'answer') {
          const pc = pcsRef.current[fromId];
          if (pc) await pc.setRemoteDescription(new RTCSessionDescription(data.sdp));
        } else if (data.type === 'ice-candidate' && data.candidate) {
          const pc = pcsRef.current[fromId];
          if (pc) await pc.addIceCandidate(new RTCIceCandidate(data.candidate)).catch(() => {});
        } else if (data.type === 'peer_left') {
          pcsRef.current[fromId]?.close();
          delete pcsRef.current[fromId];
          setRemotePeers((prev) => {
            const copy = { ...prev };
            delete copy[fromId];
            return copy;
          });
        }
      };
    }

    connectRoom();

    return () => {
      active = false;
      wsRef.current?.close();
      Object.values(pcsRef.current).forEach((pc) => pc.close());
      pcsRef.current = {};
      screenStreamRef.current?.getTracks().forEach((t) => t.stop());
      localStreamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, [meeting.id, initLocalMedia]);

  const toggleMic = () => {
    const next = !micOn;
    localStreamRef.current?.getAudioTracks().forEach((t) => { t.enabled = next; });
    setMicOn(next);
  };

  const toggleCam = () => {
    const next = !camOn;
    localStreamRef.current?.getVideoTracks().forEach((t) => { t.enabled = next; });
    setCamOn(next);
  };

  const stopScreenShare = () => {
    screenStreamRef.current?.getTracks().forEach((t) => t.stop());
    screenStreamRef.current = null;
    setSharing(false);
    const camTrack = localStreamRef.current?.getVideoTracks()[0];
    if (camTrack) {
      if (localVideoRef.current) localVideoRef.current.srcObject = localStreamRef.current;
      Object.values(pcsRef.current).forEach((pc) => {
        const sender = pc.getSenders().find((s) => s.track?.kind === 'video');
        if (sender) sender.replaceTrack(camTrack);
      });
    }
  };

  const toggleScreenShare = async () => {
    if (sharing) {
      stopScreenShare();
      return;
    }
    try {
      const screen = await navigator.mediaDevices.getDisplayMedia({ video: true });
      const screenTrack = screen.getVideoTracks()[0];
      screenStreamRef.current = screen;
      setSharing(true);
      if (localVideoRef.current) localVideoRef.current.srcObject = screen;
      Object.values(pcsRef.current).forEach((pc) => {
        const sender = pc.getSenders().find((s) => s.track?.kind === 'video');
        if (sender) sender.replaceTrack(screenTrack);
      });
      screenTrack.onended = () => stopScreenShare();
    } catch (err) {
      toast.error(err.message || 'Screen sharing permission denied.');
    }
  };

  const handleEndMeeting = async () => {
    try {
      await api.post(`/api/engagement/meetings/${meeting.id}/end`);
      toast.success('Meeting ended for everyone');
    } catch {
      // ignore
    }
    onClose();
  };

  const fmtTime = (s) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
  const peerIds = Object.keys(remotePeers);

  return (
    <div className="fixed inset-0 z-50 bg-slate-950 text-white flex flex-col">
      <div className="h-14 px-5 border-b border-white/10 flex items-center justify-between text-sm">
        <div className="flex items-center gap-3 min-w-0">
          <span className="font-bold truncate">{meeting.title}</span>
          <span className={`text-xs ${connStatus.includes('Connected') ? 'text-emerald-400' : 'text-amber-400'}`}>{connStatus}</span>
          <span className="text-xs text-slate-400 font-mono">{fmtTime(seconds)}</span>
        </div>
        <div className="inline-flex items-center gap-1.5 text-xs text-slate-300 shrink-0">
          <Users className="w-4 h-4" /> {peerIds.length + 1} participant(s)
        </div>
      </div>

      {mediaError && (
        <div className="mx-4 mt-3 rounded-xl bg-amber-500/15 border border-amber-400/40 px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs text-amber-200">
          <span className="flex items-center gap-2"><AlertTriangle className="w-4 h-4 shrink-0" /> {mediaError}</span>
          <button onClick={initLocalMedia} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500 text-slate-950 font-semibold hover:bg-amber-400">
            <RefreshCw className="w-3.5 h-3.5" /> Retry Camera & Mic
          </button>
        </div>
      )}

      <div className="flex-1 p-4 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 overflow-y-auto">
        <div className="relative bg-slate-900 rounded-2xl overflow-hidden border border-white/10 min-h-[240px]">
          <video ref={localVideoRef} autoPlay muted playsInline className="w-full h-full object-cover" />
          <span className="absolute bottom-3 left-3 px-2.5 py-1 rounded-lg bg-black/60 text-xs font-semibold">
            {user?.full_name} (You){sharing ? ' • Sharing Screen' : ''}
          </span>
        </div>
        {peerIds.map((pid) => (
          <RemoteVideoTile key={pid} peerId={pid} stream={remotePeers[pid]} />
        ))}
      </div>

      <div className="h-20 border-t border-white/10 flex items-center justify-center gap-3 px-4">
        <button onClick={toggleMic} className={`p-3.5 rounded-full transition ${micOn ? 'bg-slate-800 hover:bg-slate-700' : 'bg-rose-600 hover:bg-rose-700'}`} title={micOn ? 'Mute' : 'Unmute'}>
          {micOn ? <Mic className="w-5 h-5" /> : <MicOff className="w-5 h-5" />}
        </button>
        <button onClick={toggleCam} className={`p-3.5 rounded-full transition ${camOn ? 'bg-slate-800 hover:bg-slate-700' : 'bg-rose-600 hover:bg-rose-700'}`} title={camOn ? 'Turn off camera' : 'Turn on camera'}>
          {camOn ? <Video className="w-5 h-5" /> : <VideoOff className="w-5 h-5" />}
        </button>
        <button onClick={toggleScreenShare} className={`p-3.5 rounded-full transition ${sharing ? 'bg-brand-600 hover:bg-brand-700' : 'bg-slate-800 hover:bg-slate-700'}`} title={sharing ? 'Stop Sharing' : 'Share Screen'}>
          <MonitorUp className="w-5 h-5" />
        </button>
        <button onClick={onClose} className="inline-flex items-center gap-2 px-5 py-3 rounded-full bg-slate-700 hover:bg-slate-600 text-xs font-semibold">
          <PhoneOff className="w-4 h-4" /> Leave
        </button>
        {isHost && (
          <button onClick={handleEndMeeting} className="inline-flex items-center gap-2 px-5 py-3 rounded-full bg-rose-600 hover:bg-rose-700 text-xs font-semibold">
            End for All
          </button>
        )}
      </div>
    </div>
  );
}

function RemoteVideoTile({ peerId, stream }) {
  const ref = useRef(null);
  useEffect(() => {
    if (ref.current && stream) {
      ref.current.srcObject = stream;
      ref.current.play().catch(() => {});
    }
  }, [stream]);
  return (
    <div className="relative bg-slate-900 rounded-2xl overflow-hidden border border-white/10 min-h-[240px]">
      <video ref={ref} autoPlay playsInline className="w-full h-full object-cover" />
      <span className="absolute bottom-3 left-3 px-2.5 py-1 rounded-lg bg-black/60 text-xs font-semibold">
        Participant #{peerId}
      </span>
    </div>
  );
}
