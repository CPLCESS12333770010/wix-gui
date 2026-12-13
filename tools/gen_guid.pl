#!/usr/bin/perl
# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
# gen_guid.pl —— 生成 GUID，供 WiX GUI 的"外部工具"入口调用
# 用法：perl gen_guid.pl            生成 1 个大写 GUID
#       perl gen_guid.pl 5          生成 5 个
#       perl gen_guid.pl --no-brace 不带花括号
use strict;
use warnings;

my $count = 1;
my $brace = 1;
for my $arg (@ARGV) {
    if ($arg eq '--no-brace') { $brace = 0; }
    elsif ($arg =~ /^\d+$/ && $arg > 0) { $count = $arg; }
}

sub uuid4 {
    my $hex = '';
    for (1 .. 32) {
        my $r = int(rand(16));
        $hex .= sprintf('%x', $r);
    }
    # 版本位 4，变体位 8..b
    substr($hex, 12, 1) = '4';
    substr($hex, 16, 1) = ('8', '9', 'a', 'b')[int(rand(4))];
    my $u = sprintf('%s-%s-%s-%s-%s',
        substr($hex, 0, 8), substr($hex, 8, 4),
        substr($hex, 12, 4), substr($hex, 16, 4), substr($hex, 20, 12));
    $u = uc $u;
    return $brace ? "{$u}" : $u;
}

srand(time ^ $$ ^ int(rand(1000000)));
for (1 .. $count) {
    print uuid4(), "\n";
}
