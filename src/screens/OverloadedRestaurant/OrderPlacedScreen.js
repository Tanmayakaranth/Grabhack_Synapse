import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { useEffect, useState } from "react";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";

const API_URL = "http://192.168.0.151:5001";

const OrderPlacedScreen = ({ route }) => {
  const restId = route?.params?.restaurantId; // safely get restaurantId
  const restaurantName = route?.params?.restaurantName || "Your Restaurant";
  const items = route?.params?.items || [];

  const [eta, setEta] = useState(null);
  const [orderStatus, setOrderStatus] = useState("loading");
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!restId) {
      setError("Restaurant ID missing.");
      setOrderStatus(null);
      return;
    }

    const fetchETA = async () => {
      try {
        const res = await fetch(`${API_URL}/restaurant/${restId}`);
        const data = await res.json();

        if (data.eta_minutes) {
          setEta(Math.round(data.eta_minutes));
          setOrderStatus("on-track");
        } else {
          setEta(null);
          setOrderStatus("delayed");
        }
      } catch (err) {
        console.error("Error fetching ETA:", err);
        setError("Failed to fetch ETA");
      }
    };

    fetchETA();
    const interval = setInterval(fetchETA, 15000); // refresh ETA every 15s
    return () => clearInterval(interval);
  }, [restId]);

  const renderOnTrackView = () => (
    <View style={styles.statusCard}>
      <Ionicons name="checkmark-circle-outline" size={50} color="#8b5cf6" style={styles.icon} />
      <Text style={styles.statusTitle}>Order on Track</Text>
      <Text style={styles.statusDescription}>
        {`Your order from ${restaurantName} is being prepared.\nEstimated delivery in ${eta ?? "--"} min.`}
      </Text>
      <Text style={styles.itemsText}>Items: {items.join(", ")}</Text>
    </View>
  );

  const renderDelayedView = () => (
    <View style={styles.alertContainer}>
      <Ionicons name="alert-circle-outline" size={30} color="#8b5cf6" />
      <Text style={styles.alertTitle}>Potential Delay</Text>
      <Text style={styles.alertText}>The restaurant's prep time is longer than expected.</Text>
      <Text style={styles.newETAText}>Updated ETA: {eta ?? "--"} min</Text>
    </View>
  );

  if (orderStatus === "loading") {
    return (
      <LinearGradient colors={["#1e293b", "#334155"]} style={styles.background}>
        <View style={{ flex: 1, justifyContent: "center", alignItems: "center" }}>
          <ActivityIndicator size="large" color="#8b5cf6" />
          <Text style={{ color: "#fff", marginTop: 10 }}>Fetching ETA...</Text>
        </View>
      </LinearGradient>
    );
  }

  if (error) {
    return (
      <LinearGradient colors={["#1e293b", "#334155"]} style={styles.background}>
        <View style={{ flex: 1, justifyContent: "center", alignItems: "center" }}>
          <Text style={{ color: "red" }}>{error}</Text>
        </View>
      </LinearGradient>
    );
  }

  return (
    <LinearGradient colors={["#1e293b", "#334155"]} style={styles.background}>
      <ScrollView contentContainerStyle={styles.scrollContainer}>
        <Text style={styles.mainTitle}>Order Placed</Text>
        <Text style={styles.description}>Monitor your order status in real time</Text>
        {orderStatus === "on-track" && renderOnTrackView()}
        {orderStatus === "delayed" && renderDelayedView()}
      </ScrollView>
    </LinearGradient>
  );
};

const styles = StyleSheet.create({
  background: { flex: 1 },
  scrollContainer: { paddingVertical: 40, paddingHorizontal: 20 },
  mainTitle: { fontSize: 28, fontWeight: "bold", color: "#8b5cf6", textAlign: "center", marginBottom: 10 },
  description: { fontSize: 16, color: "#9ca3af", textAlign: "center", marginBottom: 20 },
  statusCard: { backgroundColor: "rgba(255,255,255,0.1)", borderRadius: 20, padding: 20, alignItems: "center", marginBottom: 20 },
  icon: { marginBottom: 10 },
  statusTitle: { fontSize: 20, fontWeight: "600", color: "#fff", marginBottom: 10 },
  statusDescription: { fontSize: 14, color: "#e5e7eb", textAlign: "center", lineHeight: 20, marginBottom: 10 },
  itemsText: { fontSize: 14, color: "#fff", marginTop: 5 },
  alertContainer: { backgroundColor: "rgba(139,92,246,0.2)", borderRadius: 20, padding: 20, alignItems: "center", marginBottom: 20, borderWidth: 1, borderColor: "#8b5cf6" },
  alertTitle: { fontSize: 18, fontWeight: "bold", color: "#fff", marginTop: 10 },
  alertText: { fontSize: 14, color: "#e5e7eb", textAlign: "center", marginTop: 5 },
  newETAText: { fontSize: 16, fontWeight: "bold", color: "#8b5cf6", marginTop: 10 },
});

export default OrderPlacedScreen;