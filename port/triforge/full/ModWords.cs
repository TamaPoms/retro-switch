using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace Triforge.Presentation.Ui;

/// <summary>
/// The mods' texts in the player's language (Retro Switch's build for the Switch 2). Triforge translates its own texts, not the mods'
/// (theirs are written in their code, in English): here a translation (mods.&lt;code&gt;.po, the English then its translation) is
/// looked up where <see cref="UiPainter"/> measures and draws a text. A text is found whole, or by a pattern with values in it
/// ("Floor {0}" for "Floor 12"), or, for a text a mod puts together from pieces, piece by piece (msgctxt "piece": each replaced where
/// it is found in it, the longest first); what is not in the file stays as written. Found texts are kept (a menu draws the same each
/// frame).
/// </summary>
internal static class ModWords
{
    private static Dictionary<string, string> s_whole;
    private static List<(string Has, Regex Find, string[] Parts, int[] Order)> s_patterns;
    private static List<(string En, string Tr)> s_pieces;
    private static readonly ConcurrentDictionary<string, string> s_seen = new();
    private const int MostSeen = 8192;

    /// <summary>The translations of these files (the later ones win); none there: nothing changes.</summary>
    public static void Load(params string[] files)
    {
        var whole = new Dictionary<string, string>(StringComparer.Ordinal);
        var pieces = new Dictionary<string, string>(StringComparer.Ordinal);
        foreach (string file in files)
            if (file != null && File.Exists(file))
                foreach (var (ctx, en, tr) in Read(file))
                    if (en.Length != 0 && tr.Length != 0)
                        (ctx == "piece" ? pieces : whole)[en] = tr;
        var patterns = new List<(string, Regex, string[], int[])>();
        foreach (var (en, tr) in whole)
            if (Pattern(en, tr) is { } p)
                patterns.Add(p);
        s_pieces = pieces.OrderByDescending(p => p.Key.Length).Select(p => (p.Key, p.Value)).ToList();
        s_whole = whole.Count == 0 && pieces.Count == 0 ? null : whole;
        s_patterns = patterns;
        s_seen.Clear();
        Console.WriteLine($"Triforge: {whole.Count} mod texts translated ({patterns.Count} with values), {pieces.Count} pieces");
    }

    /// <summary>The translation of a text (itself if there is none).</summary>
    public static string Say(string text)
    {
        if (s_whole == null || string.IsNullOrEmpty(text))
            return text;
        if (s_seen.TryGetValue(text, out string said))
            return said;
        said = Find(text);
        if (s_seen.Count > MostSeen)
            s_seen.Clear();
        s_seen[text] = said;
        return said;
    }

    private static string Find(string text)
    {
        if (s_whole.TryGetValue(text, out string t))
            return t;
        // (a text of several lines: each line on its own)
        if (text.IndexOf('\n') >= 0)
        {
            string[] lines = text.Split('\n');
            bool any = false;
            for (int i = 0; i < lines.Length; i++)
            {
                string line = Find(lines[i]);
                any |= !ReferenceEquals(line, lines[i]) && line != lines[i];
                lines[i] = line;
            }
            return any ? string.Join("\n", lines) : text;
        }
        foreach (var (has, find, parts, order) in s_patterns)
        {
            if (!text.Contains(has, StringComparison.Ordinal))   // (its longest words first: most are not it)
                continue;
            var m = find.Match(text);
            if (!m.Success)
                continue;
            var sb = new StringBuilder();
            for (int i = 0; i < parts.Length; i++)
            {
                sb.Append(parts[i]);
                if (i < order.Length)
                {
                    // (a value that is a text of its own: translated too, "{0} found" with an item's name, or a piece of
                    // what the mod put together: shorter than the text, so this ends)
                    string value = m.Groups[order[i] + 1].Value;
                    sb.Append(value.Length < text.Length ? Find(value) : value);
                }
            }
            return sb.ToString();
        }
        string put = text;
        foreach (var (en, tr) in s_pieces)
            if (put.Contains(en, StringComparison.Ordinal))
                put = put.Replace(en, tr, StringComparison.Ordinal);
        return put;
    }

    // "Floor {0} of {1}" → a regex for the English, and the translation cut at its values, with which value each place takes
    private static (string, Regex, string[], int[])? Pattern(string en, string tr)
    {
        var holes = Regex.Matches(en, @"\{(\d+)(?:[,:][^}]*)?\}");
        if (holes.Count == 0)
            return null;
        var rx = new StringBuilder("^");
        int at = 0, most = -1;
        string has = "";
        foreach (Match h in holes)
        {
            if (h.Index - at > has.Length)
                has = en[at..h.Index];
            rx.Append(Regex.Escape(en[at..h.Index]));
            int n = int.Parse(h.Groups[1].Value);
            most = Math.Max(most, n);
            rx.Append("(.+?)");
            at = h.Index + h.Length;
        }
        if (en.Length - at > has.Length)
            has = en[at..];
        rx.Append(Regex.Escape(en[at..])).Append('$');
        // the English's holes in order: the value of hole k is group k+1; the translation's {n} take the group of the English's {n}
        var groupOf = new Dictionary<int, int>();
        for (int k = 0; k < holes.Count; k++)
            groupOf.TryAdd(int.Parse(holes[k].Groups[1].Value), k);
        var parts = new List<string>();
        var order = new List<int>();
        int from = 0;
        foreach (Match h in Regex.Matches(tr, @"\{(\d+)(?:[,:][^}]*)?\}"))
        {
            if (!groupOf.TryGetValue(int.Parse(h.Groups[1].Value), out int g))
                return null;
            parts.Add(tr[from..h.Index]);
            order.Add(g);
            from = h.Index + h.Length;
        }
        parts.Add(tr[from..]);
        try
        {
            return (has, new Regex(rx.ToString(), RegexOptions.CultureInvariant | RegexOptions.Singleline), parts.ToArray(), order.ToArray());
        }
        catch (ArgumentException) { return null; }
    }

    // a .po: msgctxt "..." maybe, msgid "..." then msgstr "...", each maybe on several lines of "..."; # lines are notes
    private static IEnumerable<(string, string, string)> Read(string file)
    {
        var ctx = new StringBuilder();
        var id = new StringBuilder();
        var str = new StringBuilder();
        StringBuilder into = null;   // (the one the next "..." line goes on)
        bool pair = false;
        foreach (string raw in File.ReadLines(file))
        {
            string line = raw.Trim();
            if (line.StartsWith("msgctxt ", StringComparison.Ordinal))
            {
                if (pair)
                    yield return (ctx.ToString(), id.ToString(), str.ToString());
                pair = false;
                ctx.Clear().Append(Unquote(line[8..]));
                into = ctx;
            }
            else if (line.StartsWith("msgid ", StringComparison.Ordinal))
            {
                if (pair)
                {
                    yield return (ctx.ToString(), id.ToString(), str.ToString());
                    ctx.Clear();
                }
                else if (into != ctx)
                    ctx.Clear();
                id.Clear().Append(Unquote(line[6..]));
                str.Clear();
                into = id;
                pair = false;
            }
            else if (line.StartsWith("msgstr ", StringComparison.Ordinal))
            {
                str.Clear().Append(Unquote(line[7..]));
                into = str;
                pair = true;
            }
            else if (line.StartsWith('"') && into != null)
                into.Append(Unquote(line));
            else if (line.Length == 0)
                into = null;
        }
        if (pair)
            yield return (ctx.ToString(), id.ToString(), str.ToString());
    }

    private static string Unquote(string q)
    {
        q = q.Trim();
        if (q.Length < 2 || q[0] != '"' || q[^1] != '"')
            return "";
        var sb = new StringBuilder();
        for (int i = 1; i < q.Length - 1; i++)
        {
            char c = q[i];
            if (c == '\\' && i + 1 < q.Length - 1)
            {
                char e = q[++i];
                sb.Append(e switch { 'n' => '\n', 't' => '\t', 'r' => '\r', '"' => '"', '\\' => '\\', _ => e });
            }
            else
                sb.Append(c);
        }
        return sb.ToString();
    }
}
