/// Data models mirroring the controller's JSON (controller/app/state/models.py).

class ZoneState {
  final String zoneId;
  final String name;
  final bool power;
  final String? source;
  final int? volume;
  final bool mute;
  final bool dnd;

  ZoneState({
    required this.zoneId,
    this.name = '',
    this.power = false,
    this.source,
    this.volume,
    this.mute = false,
    this.dnd = false,
  });

  factory ZoneState.fromJson(Map<String, dynamic> j) => ZoneState(
        zoneId: j['zone_id'] as String,
        name: (j['name'] ?? '') as String,
        power: (j['power'] ?? false) as bool,
        source: j['source'] as String?,
        volume: j['volume'] as int?,
        mute: (j['mute'] ?? false) as bool,
        dnd: (j['dnd'] ?? false) as bool,
      );
}

class PowerState {
  final bool available;
  final bool? on;
  final int? onTimeSeconds;
  final DateTime? lockedUntil;

  PowerState({this.available = false, this.on, this.onTimeSeconds, this.lockedUntil});

  factory PowerState.fromJson(Map<String, dynamic> j) => PowerState(
        available: (j['available'] ?? false) as bool,
        on: j['on'] as bool?,
        onTimeSeconds: j['on_time_seconds'] as int?,
        lockedUntil: j['locked_until'] != null
            ? DateTime.tryParse(j['locked_until'] as String)
            : null,
      );

  int get lockoutSeconds {
    if (lockedUntil == null) return 0;
    final s = lockedUntil!.difference(DateTime.now().toUtc()).inSeconds;
    return s > 0 ? s : 0;
  }
}

class NowPlaying {
  final String? source;
  final String? title;
  final String? artist;
  final String? album;
  final String? state;
  final bool repeat;
  final bool random;
  final bool single;
  final bool consume;
  final double? elapsed;
  final double? duration;
  final int? songPos;
  final int? playlistLength;
  final int? volume;
  final String? bitrate;
  final String? file;

  NowPlaying({
    this.source,
    this.title,
    this.artist,
    this.album,
    this.state,
    this.repeat = false,
    this.random = false,
    this.single = false,
    this.consume = false,
    this.elapsed,
    this.duration,
    this.songPos,
    this.playlistLength,
    this.volume,
    this.bitrate,
    this.file,
  });

  bool get isPlaying => state == 'play';
  bool get isActive => state == 'play' || state == 'pause';

  static double? _d(dynamic v) => v == null ? null : (v as num).toDouble();
  static int? _i(dynamic v) => v == null ? null : (v as num).toInt();

  factory NowPlaying.fromJson(Map<String, dynamic> j) => NowPlaying(
        source: j['source'] as String?,
        title: j['title'] as String?,
        artist: j['artist'] as String?,
        album: j['album'] as String?,
        state: j['state'] as String?,
        repeat: j['repeat'] as bool? ?? false,
        random: j['random'] as bool? ?? false,
        single: j['single'] as bool? ?? false,
        consume: j['consume'] as bool? ?? false,
        elapsed: _d(j['elapsed']),
        duration: _d(j['duration']),
        songPos: _i(j['song_pos']),
        playlistLength: _i(j['playlist_length']),
        volume: _i(j['volume']),
        bitrate: j['bitrate']?.toString(),
        file: j['file'] as String?,
      );
}

class SystemState {
  final Map<String, ZoneState> zones;
  final PowerState power;
  final NowPlaying nowPlaying;

  SystemState({required this.zones, required this.power, required this.nowPlaying});

  factory SystemState.fromJson(Map<String, dynamic> j) {
    final zraw = (j['zones'] ?? {}) as Map<String, dynamic>;
    return SystemState(
      zones: zraw.map((k, v) => MapEntry(k, ZoneState.fromJson(v as Map<String, dynamic>))),
      power: PowerState.fromJson((j['power'] ?? {}) as Map<String, dynamic>),
      nowPlaying: NowPlaying.fromJson((j['now_playing'] ?? {}) as Map<String, dynamic>),
    );
  }

  static SystemState empty() =>
      SystemState(zones: {}, power: PowerState(), nowPlaying: NowPlaying());
}

class Scene {
  final String? id;
  final String name;
  Scene({this.id, required this.name});
  factory Scene.fromJson(Map<String, dynamic> j) =>
      Scene(id: j['id'] as String?, name: j['name'] as String);
}
