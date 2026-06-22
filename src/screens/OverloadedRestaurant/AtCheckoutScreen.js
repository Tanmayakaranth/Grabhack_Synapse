import { LinearGradient } from "expo-linear-gradient";
import { useState } from "react";
import { Alert, ScrollView, StyleSheet, Text, TouchableOpacity, View } from "react-native";

export default function AtCheckoutScreen({ route, navigation }) {
  // Safely extract navigation params
  const restaurantId = route?.params?.restaurantId;
  const restaurantName = route?.params?.restaurantName || "Selected Restaurant";
  const items = route?.params?.items || [];

  const [confirmed, setConfirmed] = useState(false);

  // Show message if no order is selected
  if (!restaurantId || items.length === 0) {
    return (
      <LinearGradient colors={["#1e293b", "#334155"]} style={styles.background}>
        <View style={styles.centerContainer}>
          <Text style={styles.noOrderText}>
            No order selected. Please go back and choose your items.
          </Text>
          <TouchableOpacity
            style={styles.goBackButton}
            onPress={() => navigation.navigate("PreOrder")}
          >
            <Text style={styles.goBackButtonText}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </LinearGradient>
    );
  }

  // Confirm order handler
  const handlePlaceOrder = () => {
    Alert.alert(
      "Confirm Order",
      "Do you really want to place the order?",
      [
        {
          text: "No",
          onPress: () => navigation.navigate("PreOrder"),
          style: "cancel",
        },
        {
          text: "Yes",
          onPress: () => {
            setConfirmed(true);
            navigation.navigate("OrderPlaced", {
              restaurantId,
              restaurantName,
              items,
            });
          },
        },
      ],
      { cancelable: false }
    );
  };

  return (
    <LinearGradient colors={["#1e293b", "#334155"]} style={styles.background}>
      <ScrollView contentContainerStyle={styles.scrollContainer}>
        <Text style={styles.mainTitle}>Checkout</Text>

        <View style={styles.infoCard}>
          <Text style={styles.infoText}>Restaurant: {restaurantName}</Text>
          <Text style={styles.infoText}>Items: {items.join(", ")}</Text>
        </View>

        <TouchableOpacity style={styles.placeOrderButton} onPress={handlePlaceOrder}>
          <Text style={styles.placeOrderText}>Place Order</Text>
        </TouchableOpacity>
      </ScrollView>
    </LinearGradient>
  );
}

const styles = StyleSheet.create({
  background: { flex: 1 },
  scrollContainer: { padding: 20 },
  centerContainer: { flex: 1, justifyContent: "center", alignItems: "center", padding: 20 },
  mainTitle: { fontSize: 28, fontWeight: "bold", color: "#8b5cf6", textAlign: "center", marginBottom: 20 },
  infoCard: { backgroundColor: "rgba(255,255,255,0.1)", borderRadius: 20, padding: 20, marginBottom: 20 },
  infoText: { fontSize: 16, color: "#e5e7eb", marginBottom: 8 },
  placeOrderButton: { backgroundColor: "#8b5cf6", paddingVertical: 14, borderRadius: 10, alignItems: "center" },
  placeOrderText: { color: "#fff", fontSize: 18, fontWeight: "bold" },
  noOrderText: { color: "#fff", fontSize: 16, textAlign: "center", marginBottom: 20 },
  goBackButton: { backgroundColor: "#8b5cf6", paddingVertical: 12, paddingHorizontal: 25, borderRadius: 10 },
  goBackButtonText: { color: "#fff", fontWeight: "bold", fontSize: 16 },
});
