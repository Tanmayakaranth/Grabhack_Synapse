import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  KeyboardAvoidingView,
  Platform,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";

// ─── Config ────────────────────────────────────────────────────────────────
const GEMINI_API_KEY = "YOUR_GEMINI_API_KEY_HERE"; // Replace with your actual Gemini API key
const GEMINI_URL = `https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key=${GEMINI_API_KEY}`;

// ─── System prompt ─────────────────────────────────────────────────────────
const buildSystemPrompt = (orderContext) => `
You are a smart food delivery assistant for GrabFood. 
Your job is to help users resolve issues with their current order.

Current order context:
- Restaurant: ${orderContext.restaurantName || "Unknown"}
- Items ordered: ${orderContext.items?.join(", ") || "Not specified"}
- Estimated delivery time: ${orderContext.eta ? `${orderContext.eta} minutes` : "Calculating..."}
- Traffic condition: ${orderContext.traffic || "Unknown"}
- Weather: ${orderContext.weather || "Unknown"}
- Time of day: ${orderContext.timeOfDay || "Unknown"}

Your role:
1. Help the user decide whether to wait, reorder, or cancel based on the ETA and context above.
2. Explain clearly why delays are happening (traffic, weather, restaurant prep time).
3. Suggest practical options with pros and cons.
4. Be concise, friendly, and empathetic — users are frustrated when their food is late.
5. If asked something unrelated to food delivery, politely redirect to the order topic.

Keep responses under 80 words. Be direct and helpful.
`;

// ─── Quick reply suggestions ────────────────────────────────────────────────
const QUICK_REPLIES = [
  "Why is my order delayed?",
  "Should I wait or reorder?",
  "Can I cancel my order?",
  "How's the traffic affecting delivery?",
  "What's my estimated delivery time?",
];

// ─── Component ──────────────────────────────────────────────────────────────
export default function ChatbotScreen({ route }) {
  const orderContext = {
    restaurantName: route?.params?.restaurantName || "Your Restaurant",
    items:          route?.params?.items || [],
    eta:            route?.params?.eta || null,
    traffic:        route?.params?.traffic || null,
    weather:        route?.params?.weather || null,
    timeOfDay:      route?.params?.timeOfDay || null,
  };

  const [messages, setMessages] = useState([
    {
      id:     "0",
      sender: "bot",
      text:   `Hi! I'm your GrabFood assistant 🍔\n\nYour order from **${orderContext.restaurantName}** has an ETA of **${orderContext.eta ? orderContext.eta + " min" : "unknown"}**.\n\nHow can I help you?`,
    },
  ]);
  const [input, setInput]       = useState("");
  const [loading, setLoading]   = useState(false);
  const flatListRef             = useRef(null);

  // Keep full conversation history for Gemini multi-turn
  const historyRef = useRef([]);

  useEffect(() => {
    setTimeout(() => flatListRef.current?.scrollToEnd({ animated: true }), 100);
  }, [messages]);

  const sendMessage = async (text) => {
    const userText = text || input.trim();
    if (!userText) return;

    setInput("");

    const userMsg = { id: Date.now().toString(), sender: "user", text: userText };
    setMessages((prev) => [...prev, userMsg]);
    setLoading(true);

    // Add to Gemini conversation history
    historyRef.current = [
      ...historyRef.current,
      { role: "user", parts: [{ text: userText }] },
    ];

    try {
      const body = {
        system_instruction: {
          parts: [{ text: buildSystemPrompt(orderContext) }],
        },
        contents: historyRef.current,
        generationConfig: {
          temperature:     0.7,
          maxOutputTokens: 200,
        },
      };

      const res  = await fetch(GEMINI_URL, {
        method:  "POST",
        headers: { "Content-Type": "application/json" },
        body:    JSON.stringify(body),
      });

      const data     = await res.json();
      const botReply =
        data?.candidates?.[0]?.content?.parts?.[0]?.text ||
        "Sorry, I couldn't get a response. Please try again.";

      // Add bot reply to history
      historyRef.current = [
        ...historyRef.current,
        { role: "model", parts: [{ text: botReply }] },
      ];

      setMessages((prev) => [
        ...prev,
        { id: Date.now().toString() + "_bot", sender: "bot", text: botReply },
      ]);
    } catch (err) {
      console.error("Gemini error:", err);
      setMessages((prev) => [
        ...prev,
        {
          id:     Date.now().toString() + "_err",
          sender: "bot",
          text:   "⚠️ Connection error. Please check your internet and try again.",
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const renderMessage = ({ item }) => {
    const isUser = item.sender === "user";
    return (
      <View style={[styles.msgRow, isUser ? styles.msgRowUser : styles.msgRowBot]}>
        {!isUser && (
          <View style={styles.avatar}>
            <Ionicons name="chatbubble-ellipses" size={16} color="#fff" />
          </View>
        )}
        <View style={[styles.bubble, isUser ? styles.bubbleUser : styles.bubbleBot]}>
          <Text style={[styles.bubbleText, isUser && styles.bubbleTextUser]}>
            {item.text}
          </Text>
        </View>
      </View>
    );
  };

  return (
    <LinearGradient colors={["#1e293b", "#334155"]} style={styles.bg}>
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === "ios" ? "padding" : "height"}
        keyboardVerticalOffset={90}
      >
        {/* Order context banner */}
        <View style={styles.banner}>
          <Ionicons name="receipt-outline" size={14} color="#8b5cf6" />
          <Text style={styles.bannerText}>
            {orderContext.restaurantName}
            {orderContext.eta ? `  ·  ETA ${orderContext.eta} min` : ""}
            {orderContext.weather ? `  ·  ${orderContext.weather}` : ""}
            {orderContext.traffic ? `  ·  Traffic: ${orderContext.traffic}` : ""}
          </Text>
        </View>

        {/* Messages */}
        <FlatList
          ref={flatListRef}
          data={messages}
          keyExtractor={(item) => item.id}
          renderItem={renderMessage}
          contentContainerStyle={styles.msgList}
          onContentSizeChange={() => flatListRef.current?.scrollToEnd({ animated: true })}
        />

        {/* Loading indicator */}
        {loading && (
          <View style={styles.typingRow}>
            <ActivityIndicator size="small" color="#8b5cf6" />
            <Text style={styles.typingText}>Assistant is typing...</Text>
          </View>
        )}

        {/* Quick replies */}
        {messages.length <= 2 && !loading && (
          <View style={styles.quickRow}>
            {QUICK_REPLIES.map((q, i) => (
              <TouchableOpacity
                key={i}
                style={styles.quickChip}
                onPress={() => sendMessage(q)}
              >
                <Text style={styles.quickChipText}>{q}</Text>
              </TouchableOpacity>
            ))}
          </View>
        )}

        {/* Input bar */}
        <View style={styles.inputBar}>
          <TextInput
            style={styles.input}
            value={input}
            onChangeText={setInput}
            placeholder="Ask about your order..."
            placeholderTextColor="#64748b"
            multiline
            onSubmitEditing={() => sendMessage()}
          />
          <TouchableOpacity
            style={[styles.sendBtn, (!input.trim() || loading) && styles.sendBtnDisabled]}
            onPress={() => sendMessage()}
            disabled={!input.trim() || loading}
          >
            <Ionicons name="send" size={18} color="#fff" />
          </TouchableOpacity>
        </View>
      </KeyboardAvoidingView>
    </LinearGradient>
  );
}

// ─── Styles ─────────────────────────────────────────────────────────────────
const styles = StyleSheet.create({
  bg:             { flex: 1 },
  banner: {
    flexDirection:   "row",
    alignItems:      "center",
    backgroundColor: "rgba(139,92,246,0.12)",
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: "rgba(139,92,246,0.2)",
    gap: 6,
  },
  bannerText:     { color: "#cbd5e1", fontSize: 12, flex: 1 },
  msgList:        { padding: 16, gap: 12 },
  msgRow:         { flexDirection: "row", alignItems: "flex-end", marginBottom: 8 },
  msgRowUser:     { justifyContent: "flex-end" },
  msgRowBot:      { justifyContent: "flex-start" },
  avatar: {
    width:           28,
    height:          28,
    borderRadius:    14,
    backgroundColor: "#8b5cf6",
    alignItems:      "center",
    justifyContent:  "center",
    marginRight:     8,
  },
  bubble: {
    maxWidth:     "75%",
    borderRadius: 18,
    padding:      12,
  },
  bubbleBot: {
    backgroundColor:       "rgba(255,255,255,0.1)",
    borderBottomLeftRadius: 4,
  },
  bubbleUser: {
    backgroundColor:        "#8b5cf6",
    borderBottomRightRadius: 4,
  },
  bubbleText:     { color: "#e2e8f0", fontSize: 14, lineHeight: 20 },
  bubbleTextUser: { color: "#fff" },
  typingRow: {
    flexDirection: "row",
    alignItems:    "center",
    paddingHorizontal: 20,
    paddingBottom: 8,
    gap: 8,
  },
  typingText:     { color: "#64748b", fontSize: 13 },
  quickRow: {
    flexDirection:  "row",
    flexWrap:       "wrap",
    paddingHorizontal: 12,
    paddingBottom:  8,
    gap: 8,
  },
  quickChip: {
    backgroundColor: "rgba(139,92,246,0.15)",
    borderWidth:     1,
    borderColor:     "#8b5cf6",
    borderRadius:    20,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },
  quickChipText:  { color: "#a78bfa", fontSize: 12 },
  inputBar: {
    flexDirection:   "row",
    alignItems:      "flex-end",
    padding:         12,
    gap:             10,
    borderTopWidth:  1,
    borderTopColor:  "rgba(255,255,255,0.08)",
    backgroundColor: "rgba(0,0,0,0.2)",
  },
  input: {
    flex:            1,
    backgroundColor: "rgba(255,255,255,0.08)",
    borderRadius:    22,
    paddingHorizontal: 16,
    paddingVertical: 10,
    color:           "#f1f5f9",
    fontSize:        14,
    maxHeight:       100,
  },
  sendBtn: {
    backgroundColor: "#8b5cf6",
    width:           42,
    height:          42,
    borderRadius:    21,
    alignItems:      "center",
    justifyContent:  "center",
  },
  sendBtnDisabled: { backgroundColor: "#4c1d95", opacity: 0.5 },
});