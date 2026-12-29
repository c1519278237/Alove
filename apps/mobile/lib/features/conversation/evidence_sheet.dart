import 'package:guiyin_mobile/core/material_compat.dart';

class EvidenceSheet extends StatelessWidget {
  const EvidenceSheet({super.key, required this.count, required this.rows});

  final int count;
  final Future<List<Map<String, dynamic>>> rows;

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: FutureBuilder<List<Map<String, dynamic>>>(
        future: rows,
        builder: (context, snapshot) {
          final visible = snapshot.data ?? const [];
          return ListView(
            shrinkWrap: true,
            padding: const EdgeInsets.all(24),
            children: [
              Text('本轮检索资料', style: Theme.of(context).textTheme.titleLarge),
              const Text('资料仅供核对，回复可能没有采用全部内容。'),
              if (snapshot.hasError)
                const Text('暂时无法读取，关闭后可重新查看。')
              else if (!snapshot.hasData)
                const LinearProgressIndicator()
              else if (visible.length < count)
                const Text('部分或全部资料已变更或当前不可见。'),
              for (final row in visible) ...[
                const Divider(height: 24),
                Text(row['title'] as String,
                    style: Theme.of(context).textTheme.titleMedium),
                SelectableText(row['excerpt'] as String),
              ],
            ],
          );
        },
      ),
    );
  }
}
