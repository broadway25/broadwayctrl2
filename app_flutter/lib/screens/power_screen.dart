import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../api.dart';
import '../state.dart';

/// Amp mains-power with the debounce lockout surfaced as a countdown.
class PowerScreen extends ConsumerStatefulWidget {
  const PowerScreen({super.key});
  @override
  ConsumerState<PowerScreen> createState() => _PowerScreenState();
}

class _PowerScreenState extends ConsumerState<PowerScreen> {
  int _lockout = 0;
  Timer? _timer;
  bool _busy = false;
  bool _updating = false;

  void _startCountdown(int seconds) {
    _timer?.cancel();
    setState(() => _lockout = seconds);
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      setState(() => _lockout = _lockout > 0 ? _lockout - 1 : 0);
      if (_lockout == 0) t.cancel();
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _set(bool on) async {
    setState(() => _busy = true);
    try {
      await ref.read(apiProvider).setAmpPower(on);
      setState(() => _lockout = 0);
    } on PowerLockedException catch (e) {
      _startCountdown(e.retryAfter);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Locked out — wait ${e.retryAfter}s to protect the amp')),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Power error: $e')));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _updateAndRestart() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Update & Restart'),
        content: const Text(
          'Pull the latest controller code and restart the service?\n\n'
          'The controller will be briefly unavailable and the app will '
          'reconnect automatically.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Update')),
        ],
      ),
    );
    if (ok != true) return;
    setState(() => _updating = true);
    try {
      await ref.read(apiProvider).updateAndRestart();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Updating & restarting… reconnecting shortly'),
          duration: Duration(seconds: 8),
        ));
      }
      // Give the service time to pull + restart, then refresh everything.
      await Future.delayed(const Duration(seconds: 12));
      ref.invalidate(systemStateProvider);
      ref.invalidate(configProvider);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Update failed: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _updating = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final live = ref.watch(systemStateProvider);
    final power = live.asData?.value.power;
    final on = power?.on;
    final available = power?.available ?? false;
    // Prefer our active countdown, else the server-reported lockout.
    final lockout = _lockout > 0 ? _lockout : (power?.lockoutSeconds ?? 0);

    return SingleChildScrollView(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.power_settings_new,
                size: 96,
                color: on == true ? Colors.greenAccent : Colors.grey),
            const SizedBox(height: 12),
            Text(
              !available
                  ? 'Switch unavailable'
                  : on == true
                      ? 'Amp power: ON'
                      : 'Amp power: OFF',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            if ((power?.onTimeSeconds ?? 0) > 0)
              Text('on for ${_fmt(power!.onTimeSeconds!)}'),
            const SizedBox(height: 24),
            if (lockout > 0)
              Padding(
                padding: const EdgeInsets.only(bottom: 16),
                child: Chip(
                  avatar: const Icon(Icons.lock_clock, size: 18),
                  label: Text('Locked — ${lockout}s'),
                ),
              ),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                FilledButton.icon(
                  onPressed: (_busy || !available || lockout > 0) ? null : () => _set(true),
                  icon: const Icon(Icons.power),
                  label: const Text('Turn On'),
                ),
                const SizedBox(width: 16),
                OutlinedButton.icon(
                  onPressed: (_busy || !available || lockout > 0) ? null : () => _set(false),
                  icon: const Icon(Icons.power_off),
                  label: const Text('Turn Off'),
                ),
              ],
            ),
            const SizedBox(height: 16),
            const Text(
              'Rapid on/off is blocked to protect the amplifier.',
              style: TextStyle(fontSize: 12, color: Colors.grey),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 32),
            const Divider(),
            const SizedBox(height: 8),
            Text('Controller', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 8),
            FutureBuilder<Map<String, dynamic>>(
              future: ref.read(apiProvider).getVersion(),
              builder: (c, snap) {
                if (!snap.hasData) return const SizedBox.shrink();
                final v = snap.data!;
                final commit = (v['commit'] ?? '').toString();
                final subject = (v['subject'] ?? '').toString();
                return Text(
                  'v: ${v['branch']} @ $commit'
                  '${subject.isNotEmpty ? '\n$subject' : ''}',
                  style: const TextStyle(fontSize: 12, color: Colors.grey),
                  textAlign: TextAlign.center,
                );
              },
            ),
            const SizedBox(height: 12),
            _updating
                ? const Padding(
                    padding: EdgeInsets.all(8),
                    child: SizedBox(
                      width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2)),
                  )
                : OutlinedButton.icon(
                    onPressed: _busy ? null : _updateAndRestart,
                    icon: const Icon(Icons.system_update_alt),
                    label: const Text('Update & Restart'),
                  ),
            const SizedBox(height: 4),
            const Text(
              'Pulls latest code and restarts the controller service.',
              style: TextStyle(fontSize: 11, color: Colors.grey),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }

  String _fmt(int s) {
    final h = s ~/ 3600, m = (s % 3600) ~/ 60;
    if (h > 0) return '${h}h ${m}m';
    if (m > 0) return '${m}m';
    return '${s}s';
  }
}
