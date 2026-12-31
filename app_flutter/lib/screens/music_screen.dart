import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../state.dart';

class MusicScreen extends ConsumerWidget {
  const MusicScreen({super.key});

  static const _sources = {
    'spotify': 'Spotify Connect',
    'airplay': 'AirPlay',
    'library': 'Local Library',
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final api = ref.read(apiProvider);
    final live = ref.watch(systemStateProvider);
    final np = live.asData?.value.nowPlaying;

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text('Source', style: Theme.of(context).textTheme.titleMedium),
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
        const SizedBox(height: 24),
        Card(
          child: ListTile(
            leading: const Icon(Icons.album, size: 40),
            title: Text(np?.title ?? 'Nothing playing'),
            subtitle: Text([np?.artist, np?.album].whereType<String>().join(' — ')),
            trailing: Text(np?.state ?? ''),
          ),
        ),
        const SizedBox(height: 16),
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            IconButton.filledTonal(
              iconSize: 32,
              onPressed: () => api.musicTransport('previous'),
              icon: const Icon(Icons.skip_previous),
            ),
            const SizedBox(width: 12),
            IconButton.filled(
              iconSize: 40,
              onPressed: () => api.musicTransport('play'),
              icon: const Icon(Icons.play_arrow),
            ),
            const SizedBox(width: 8),
            IconButton.filledTonal(
              iconSize: 32,
              onPressed: () => api.musicTransport('pause'),
              icon: const Icon(Icons.pause),
            ),
            const SizedBox(width: 12),
            IconButton.filledTonal(
              iconSize: 32,
              onPressed: () => api.musicTransport('next'),
              icon: const Icon(Icons.skip_next),
            ),
            const SizedBox(width: 12),
            IconButton.filledTonal(
              iconSize: 28,
              onPressed: () => api.musicTransport('repeat'),
              icon: Icon(
                Icons.repeat,
                color: (np?.repeat ?? false)
                    ? Theme.of(context).colorScheme.primary
                    : null,
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        const Center(
          child: Text(
            'Transport controls the local library. Spotify/AirPlay are controlled from their own apps.',
            style: TextStyle(fontSize: 12, color: Colors.grey),
            textAlign: TextAlign.center,
          ),
        ),
      ],
    );
  }
}
