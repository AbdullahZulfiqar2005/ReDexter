package dudeofx.eval;

public final class Check {
    public static void main(String[] args) {
        tParseTree parser = new tParseTree();
        String[] expressions = {"7+8", "3*0", "2+3*4", "sqrt(9)", "x=5", "x+3", "1.5+2.25", "10-2", "9/2"};
        double[] expected = {15, 0, 14, 3, 5, 8, 3.75, 8, 4.5};
        for (int i = 0; i < expressions.length; i++) {
            parser.Parse(expressions[i]);
            tSyntaxNode result = parser.eval();
            if (result.type != 1 || result.value != expected[i]) {
                throw new AssertionError(expressions[i] + " got " + result.value + " " + result.aux_msg);
            }
            System.out.println(expressions[i] + " = " + result.value);
        }
    }
}
