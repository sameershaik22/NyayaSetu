import NextAuth from "next-auth";
import CredentialsProvider from "next-auth/providers/credentials";

const handler = NextAuth({
  providers: [
    CredentialsProvider({
      name: "Government ID",
      credentials: {
        username: { label: "Officer ID", type: "text", placeholder: "admin" },
        password: { label: "Password", type: "password", placeholder: "admin" }
      },
      async authorize(credentials) {
        // Mock authentication for development
        if (credentials?.username === "admin" && credentials?.password === "admin") {
          return { id: "1", name: "District Collector", email: "collector@nic.in", role: "admin" };
        } else if (credentials?.username === "clerk" && credentials?.password === "clerk") {
          return { id: "2", name: "Data Entry Clerk", email: "clerk@nic.in", role: "clerk" };
        }
        return null;
      }
    })
  ],
  callbacks: {
    async jwt({ token, user }) {
      if (user) {
        const role = (user as { role?: string }).role;
        if (role) token.role = role;
      }
      return token;
    },
    async session({ session, token }) {
      if (session?.user) {
        (session.user as typeof session.user & { role?: string }).role = token.role as string | undefined;
      }
      return session;
    }
  },
  pages: {
    signIn: '/login', // We'll assume a custom login page, or it falls back to default
  },
  session: {
    strategy: "jwt",
  },
  secret: process.env.NEXTAUTH_SECRET || "nyayasetu-super-secret-key-for-dev",
});

export { handler as GET, handler as POST };
