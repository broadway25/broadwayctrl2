import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models.dart';
import '../state.dart';

class ZonesScreen extends ConsumerWidget {
  const ZonesScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final live = ref.watch(systemStateProvider);
    final config = ref.watch(configProvider);

    return live.when(
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (e, _) => Center(child: Text('Not connected\n$e', textAlign: TextAlign.center)),
      data: (state) {
        final api = ref.read(apiProvider);
        final inputs = config.asData?.value['inputs'] as Map<String, dynamic>? ?? {};
        final zones = state.zones.values.toList()
          ..sort((a, b) => a.zoneId.compareTo(b.zoneId));
        final anyMuted = zones.any((z) => z.mute);
        return ListView(
          padding: const EdgeInsets.all(12),
          children: [
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => api.setMuteAll(true),
                    icon: const Icon(Icons.volume_off),
                    label: const Text('Mute All'),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: anyMuted ? () => api.setMuteAll(false) : null,
                    icon: const Icon(Icons.volume_up),
                    label: const Text('Unmute All'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            for (final z in zones) _ZoneCard(zone: z, inputs: inputs),
          ],
        );
      },
    );
  }
}

class _ZoneCard extends ConsumerStatefulWidget {
  const _ZoneCard({required this.zone, required this.inputs});
  final ZoneState zone;
  final Map<String, dynamic> inputs;

  @override
  ConsumerState<_ZoneCard> createState() => _ZoneCardState();
}

class _ZoneCardState extends ConsumerState<_ZoneCard> {
  // While dragging, hold the thumb position locally so it follows the finger
  // (Slider is a controlled widget — without this it snaps back). Released once
  // live feedback reports the new volume.
  double? _dragVolume;

  @override
  void didUpdateWidget(covariant _ZoneCard old) {
    super.didUpdateWidget(old);
    if (widget.zone.volume != old.zone.volume) _dragVolume = null;
  }

  // Non-linear scale: the 40–60 band occupies the top 3/4 of the slider's
  // travel (fine control where listening happens); 0–40 is compressed into the
  // bottom 1/4. The Slider runs on a 0..1 position; we convert to/from volume.
  static const double _breakVol = 40, _breakPos = 0.25, _maxVol = 60;
  double _volToPos(double v) => v <= _breakVol
      ? (v / _breakVol) * _breakPos
      : _breakPos + ((v - _breakVol) / (_maxVol - _breakVol)) * (1 - _breakPos);
  double _posToVol(double p) => p <= _breakPos
      ? (p / _breakPos) * _breakVol
      : _breakVol + ((p - _breakPos) / (1 - _breakPos)) * (_maxVol - _breakVol);

  @override
  Widget build(BuildContext context) {
    final zone = widget.zone;
    final inputs = widget.inputs;
    final api = ref.read(apiProvider);
    final vol =
        (_dragVolume ?? (zone.volume ?? 0).toDouble()).clamp(0.0, 60.0).toDouble();
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(zone.name.isEmpty ? 'Zone ${zone.zoneId}' : zone.name,
                      style: Theme.of(context).textTheme.titleMedium),
                ),
                IconButton(
                  icon: Icon(zone.mute ? Icons.volume_off : Icons.volume_up),
                  color: zone.mute ? Colors.redAccent : null,
                  onPressed: () => api.setMute(zone.zoneId, !zone.mute),
                ),
                Switch(
                  value: zone.power,
                  onChanged: (v) => api.setPower(zone.zoneId, v),
                ),
              ],
            ),
            Row(
              children: [
                const Text('Source'),
                const SizedBox(width: 12),
                DropdownButton<String>(
                  value: inputs.containsKey(zone.source) ? zone.source : null,
                  hint: const Text('—'),
                  items: [
                    for (final e in inputs.entries)
                      DropdownMenuItem(value: e.key, child: Text(e.value as String)),
                  ],
                  onChanged: (v) {
                    if (v != null) api.setSource(zone.zoneId, v);
                  },
                ),
              ],
            ),
            Row(
              children: [
                const Icon(Icons.volume_down, size: 20),
                Expanded(
                  child: Slider(
                    min: 0.0,
                    max: 1.0,
                    value: _volToPos(vol).clamp(0.0, 1.0),
                    label: '${vol.round()}',
                    onChanged: (p) => setState(() => _dragVolume = _posToVol(p)),
                    onChangeEnd: (p) =>
                        api.setVolume(zone.zoneId, _posToVol(p).round().clamp(1, 60)),
                  ),
                ),
                SizedBox(width: 28, child: Text('${vol.round()}')),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
