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
        final inputs = config.asData?.value['inputs'] as Map<String, dynamic>? ?? {};
        final zones = state.zones.values.toList()
          ..sort((a, b) => a.zoneId.compareTo(b.zoneId));
        return ListView(
          padding: const EdgeInsets.all(12),
          children: [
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
                    min: 0,
                    max: 60,
                    divisions: 60,
                    value: vol,
                    label: '${vol.round()}',
                    onChanged: (v) => setState(() => _dragVolume = v),
                    onChangeEnd: (v) =>
                        api.setVolume(zone.zoneId, v.round().clamp(1, 60)),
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
