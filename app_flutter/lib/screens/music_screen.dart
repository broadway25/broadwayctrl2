import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../api.dart';
import '../models.dart';
import '../state.dart';

class MusicScreen extends ConsumerStatefulWidget {
  const MusicScreen({super.key});

  @override
  ConsumerState<MusicScreen> createState() => _MusicScreenState();
}

class _MusicScreenState extends ConsumerState<MusicScreen> {
  static const _sources = {
    'spotify': 'Spotify Connect',
    'airplay': 'AirPlay',
    'library': 'Local Library',
  };

  NowPlaying? _np;
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _refresh();
    // Poll now-playing so elapsed time and track info stay live (like `mpc`).
    _timer = Timer.periodic(const Duration(seconds: 2), (_) => _refresh());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _refresh() async {
    try {
      final np = await ref.read(apiProvider).getNowPlaying();
      if (mounted) setState(() => _np = np);
    } catch (_) {
      // leave the last known value on a transient error
    }
  }

  Future<void> _openFolders() async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _FolderBrowser(
        api: ref.read(apiProvider),
        onPlayed: (msg) {
          _refresh();
          if (mounted) {
            ScaffoldMessenger.of(context)
                .showSnackBar(SnackBar(content: Text(msg)));
          }
        },
      ),
    );
    await _refresh();
  }

  Future<void> _transport(String action) async {
    try {
      await ref.read(apiProvider).musicTransport(action);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('$action failed: $e')));
      }
    }
    await _refresh();
  }

  static String _fmtTime(double? secs) {
    if (secs == null) return '--:--';
    final s = secs.round();
    final m = s ~/ 60, r = s % 60;
    return '$m:${r.toString().padLeft(2, '0')}';
  }

  @override
  Widget build(BuildContext context) {
    final api = ref.read(apiProvider);
    final np = _np;
    final theme = Theme.of(context);

    final elapsed = np?.elapsed ?? 0;
    final duration = np?.duration ?? 0;
    final progress =
        (duration > 0) ? (elapsed / duration).clamp(0.0, 1.0) : 0.0;
    final pct = (progress * 100).round();

    final hasTrack = (np?.title != null) || (np?.isActive ?? false);
    final stateLabel = switch (np?.state) {
      'play' => 'playing',
      'pause' => 'paused',
      'stop' => 'stopped',
      _ => '—',
    };

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text('Source', style: theme.textTheme.titleMedium),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          children: [
            for (final e in _sources.entries)
              ChoiceChip(
                label: Text(e.value),
                selected: np?.source == e.key,
                onSelected: (_) => api.selectMusicSource(e.key),
              ),
          ],
        ),
        const SizedBox(height: 12),
        OutlinedButton.icon(
          onPressed: _openFolders,
          icon: const Icon(Icons.folder_open),
          label: const Text('Browse & play a folder'),
        ),
        const SizedBox(height: 20),

        // --- Now playing (formatted like `mpc status`) ---
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(
                      np?.isPlaying == true
                          ? Icons.music_note
                          : Icons.music_off,
                      size: 36,
                      color: np?.isPlaying == true
                          ? theme.colorScheme.primary
                          : theme.disabledColor,
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            np?.title ?? 'Nothing playing',
                            style: theme.textTheme.titleMedium,
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                          ),
                          if ((np?.artist ?? '').isNotEmpty ||
                              (np?.album ?? '').isNotEmpty)
                            Text(
                              [np?.artist, np?.album]
                                  .whereType<String>()
                                  .where((s) => s.isNotEmpty)
                                  .join(' — '),
                              style: theme.textTheme.bodyMedium
                                  ?.copyWith(color: theme.hintColor),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),

                // state line:  [playing]  #4/14   1:23 / 3:45  (37%)
                DefaultTextStyle(
                  style: theme.textTheme.bodySmall!
                      .copyWith(fontFeatures: const [], color: theme.hintColor),
                  child: Row(
                    children: [
                      _Badge(stateLabel,
                          active: np?.isActive ?? false, theme: theme),
                      const SizedBox(width: 10),
                      if (np?.songPos != null && np?.playlistLength != null)
                        Text('#${np!.songPos}/${np.playlistLength}'),
                      const Spacer(),
                      if (hasTrack)
                        Text(
                          '${_fmtTime(np?.elapsed)} / ${_fmtTime(np?.duration)}'
                          '${duration > 0 ? '  ($pct%)' : ''}',
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: 6),
                LinearProgressIndicator(
                  value: duration > 0 ? progress : null,
                  minHeight: 4,
                  backgroundColor: theme.colorScheme.surfaceContainerHighest,
                ),
                const SizedBox(height: 12),

                // flags line:  vol 80%  ·  repeat on  ·  random off  ·  single off
                Wrap(
                  spacing: 12,
                  runSpacing: 4,
                  children: [
                    if ((np?.volume ?? -1) >= 0) Text('vol ${np!.volume}%'),
                    Text('repeat ${_onoff(np?.repeat)}'),
                    Text('random ${_onoff(np?.random)}'),
                    Text('single ${_onoff(np?.single)}'),
                    Text('consume ${_onoff(np?.consume)}'),
                    if ((np?.bitrate ?? '0') != '0' && np?.bitrate != null)
                      Text('${np!.bitrate} kbps'),
                  ].map((w) => DefaultTextStyle(
                        style: theme.textTheme.bodySmall!
                            .copyWith(color: theme.hintColor),
                        child: w,
                      )).toList(),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),

        // --- transport ---
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            IconButton.filledTonal(
              iconSize: 32,
              onPressed: () => _transport('previous'),
              icon: const Icon(Icons.skip_previous),
            ),
            const SizedBox(width: 12),
            IconButton.filled(
              iconSize: 40,
              onPressed: () =>
                  _transport(np?.isPlaying == true ? 'pause' : 'play'),
              icon: Icon(np?.isPlaying == true ? Icons.pause : Icons.play_arrow),
            ),
            const SizedBox(width: 8),
            IconButton.filledTonal(
              iconSize: 32,
              onPressed: () => _transport('stop'),
              icon: const Icon(Icons.stop),
            ),
            const SizedBox(width: 12),
            IconButton.filledTonal(
              iconSize: 32,
              onPressed: () => _transport('next'),
              icon: const Icon(Icons.skip_next),
            ),
            const SizedBox(width: 12),
            IconButton.filledTonal(
              iconSize: 28,
              onPressed: () => _transport('repeat'),
              icon: Icon(
                Icons.repeat,
                color: (np?.repeat ?? false) ? theme.colorScheme.primary : null,
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        const Center(
          child: Text(
            'Transport controls the local library (MPD). Spotify/AirPlay are controlled from their own apps.',
            style: TextStyle(fontSize: 12, color: Colors.grey),
            textAlign: TextAlign.center,
          ),
        ),
      ],
    );
  }

  static String _onoff(bool? v) => (v ?? false) ? 'on' : 'off';
}

/// Navigable folder browser (bottom sheet). Tap a folder name to drill in;
/// tap ▶ to queue + play that folder. "Play this folder" plays the current one.
class _FolderBrowser extends StatefulWidget {
  const _FolderBrowser({required this.api, required this.onPlayed});
  final Api api;
  final void Function(String message) onPlayed;

  @override
  State<_FolderBrowser> createState() => _FolderBrowserState();
}

class _FolderBrowserState extends State<_FolderBrowser> {
  String _path = '';
  List<Map<String, dynamic>> _folders = [];
  int _fileCount = 0;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load('');
  }

  Future<void> _load(String path) async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await widget.api.listFolders(path);
      setState(() {
        _path = path;
        _folders = (res['folders'] as List).cast<Map<String, dynamic>>();
        _fileCount = (res['file_count'] as int?) ?? 0;
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = '$e';
        _loading = false;
      });
    }
  }

  Future<void> _play(String folder) async {
    try {
      final res = await widget.api.playFolder(folder);
      final n = res['queued'] ?? 0;
      if (mounted) Navigator.pop(context);
      widget.onPlayed('Playing "$folder" — $n track(s)');
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Play failed: $e')));
      }
    }
  }

  Future<void> _rescan() async {
    setState(() => _loading = true);
    try {
      await widget.api.rescanLibrary();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Rescanning library…')),
        );
      }
      // Give MPD a moment to index, then reload the current folder.
      await Future.delayed(const Duration(seconds: 2));
      await _load(_path);
    } catch (e) {
      if (mounted) {
        setState(() => _loading = false);
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Rescan failed: $e')));
      }
    }
  }

  String get _parent => _path.contains('/')
      ? _path.substring(0, _path.lastIndexOf('/'))
      : '';

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return SafeArea(
      child: SizedBox(
        height: MediaQuery.of(context).size.height * 0.7,
        child: Column(
          children: [
            // Header: back + breadcrumb + play-current
            Padding(
              padding: const EdgeInsets.fromLTRB(8, 0, 8, 4),
              child: Row(
                children: [
                  IconButton(
                    icon: const Icon(Icons.arrow_back),
                    onPressed: _path.isEmpty ? null : () => _load(_parent),
                  ),
                  Expanded(
                    child: Text(
                      _path.isEmpty ? 'Music' : _path,
                      style: theme.textTheme.titleMedium,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  IconButton(
                    icon: const Icon(Icons.refresh),
                    tooltip: 'Rescan library',
                    onPressed: _loading ? null : _rescan,
                  ),
                  if (_path.isNotEmpty)
                    FilledButton.icon(
                      onPressed: () => _play(_path),
                      icon: const Icon(Icons.play_arrow),
                      label: const Text('Play folder'),
                    ),
                ],
              ),
            ),
            const Divider(height: 1),
            Expanded(
              child: _loading
                  ? const Center(child: CircularProgressIndicator())
                  : _error != null
                      ? Center(
                          child: Padding(
                            padding: const EdgeInsets.all(24),
                            child: Text('Could not load folders\n$_error',
                                textAlign: TextAlign.center),
                          ),
                        )
                      : _folders.isEmpty
                          ? Center(
                              child: Text(
                                _fileCount > 0
                                    ? 'No subfolders — $_fileCount track(s) here.\nUse "Play folder" above.'
                                    : 'Empty folder.',
                                textAlign: TextAlign.center,
                                style: TextStyle(color: theme.hintColor),
                              ),
                            )
                          : ListView.builder(
                              itemCount: _folders.length,
                              itemBuilder: (c, i) {
                                final f = _folders[i];
                                final name = f['name'] as String;
                                final path = f['path'] as String;
                                return ListTile(
                                  leading: const Icon(Icons.folder),
                                  title: Text(name),
                                  onTap: () => _load(path), // drill in
                                  trailing: IconButton(
                                    icon: const Icon(Icons.play_circle_fill),
                                    tooltip: 'Play this folder',
                                    onPressed: () => _play(path),
                                  ),
                                );
                              },
                            ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Badge extends StatelessWidget {
  const _Badge(this.label, {required this.active, required this.theme});
  final String label;
  final bool active;
  final ThemeData theme;

  @override
  Widget build(BuildContext context) {
    final c = active ? theme.colorScheme.primary : theme.disabledColor;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        border: Border.all(color: c),
        borderRadius: BorderRadius.circular(4),
      ),
      child: Text('[$label]',
          style: theme.textTheme.bodySmall?.copyWith(color: c)),
    );
  }
}
